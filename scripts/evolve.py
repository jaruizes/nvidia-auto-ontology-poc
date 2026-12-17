"""Pipeline de cambio: el modelo SQL cambia y la ontología se actualiza sin tocar las aplicaciones.

  publish  --version 1.0.0   verifica una versión contra la fuente y la publica (estado inicial)
  change   --version 1.1.0   migra la fuente y ejecuta el pipeline completo:
                               1. migra el esquema (la migración del caso 7)
                               2. detecta qué ha cambiado frente al esquema de la versión publicada
                               3. mide el impacto: qué partes de la ontología publicada se rompen
                               4. propone reparaciones automáticas (renombrados) y las compara con lo curado
                               5. verifica la versión nueva del contrato (SQL e interfaz de cada métrica)
                               6. NVIDIA: reingesta, recompila, aplica y certifica la versión (si está arrancado)
                               7. publica la versión: las aplicaciones la usan en su siguiente petición
                               8. exporta la versión a Apache Ossie para otras plataformas
  rollback --version 1.1.0   deshace la migración y vuelve a publicar la versión anterior
  reset                      deshace hasta la primera versión (para repetir la demo)
  status                     versión publicada y últimos eventos

Si algo no verifica, no se publica: las aplicaciones siguen con la versión anterior.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
import registry  # noqa: E402
from adapter import load_contract, vt  # noqa: E402

SCHEMAS = ("crm", "ecommerce", "pos", "finance", "inventory", "marketing")
MIGRATIONS = ROOT / "use-cases/07-ciclo-de-vida/migrations"
ICON = {"ok": "✓", "warn": "!", "error": "✗", "skip": "·", "run": "…"}


# --- Conexiones ----------------------------------------------------------------
def reader():
    from case import connect
    return connect()


def admin():
    """Propietario de la base: solo para aplicar migraciones."""
    import os

    import psycopg
    from dotenv import dotenv_values

    dsn = os.getenv("NOVARETAIL_ADMIN_DSN")
    if not dsn:
        cfg = dotenv_values(ROOT / ".env")
        dsn = psycopg.conninfo.make_conninfo(host="127.0.0.1", port=cfg.get("POSTGRES_PORT", "5434"), dbname="novaretail",
                                             user="novaretail", password=cfg["POSTGRES_PASSWORD"], connect_timeout=5)
    return psycopg.connect(dsn)


# --- Esquema ---------------------------------------------------------------------
def fingerprint(conn):
    """{schema.tabla: {columna: tipo}} de los esquemas operacionales."""
    with conn.cursor() as cur:
        cur.execute("""SELECT table_schema || '.' || table_name, column_name, data_type FROM information_schema.columns
                       WHERE table_schema = ANY(%s) ORDER BY 1, ordinal_position""", (list(SCHEMAS),))
        out = {}
        for table, column, dtype in cur.fetchall():
            out.setdefault(table, {})[column] = dtype
    conn.rollback()
    return out


def diff_schema(before, after):
    """Tablas y columnas añadidas o quitadas. Un par quitada/añadida del mismo tipo en una tabla es un renombrado."""
    d = {"added_tables": sorted(set(after) - set(before)), "removed_tables": sorted(set(before) - set(after)),
         "added_columns": [], "removed_columns": [], "renamed_columns": []}
    for table in sorted(set(before) & set(after)):
        gone = [c for c in before[table] if c not in after[table]]
        new = [c for c in after[table] if c not in before[table]]
        if len(gone) == 1 and len(new) == 1 and before[table][gone[0]] == after[table][new[0]]:
            d["renamed_columns"].append([table, gone[0], new[0]])
            continue
        d["added_columns"] += [f"{table}.{c}" for c in new]
        d["removed_columns"] += [f"{table}.{c}" for c in gone]
    return d


def describe_diff(d):
    parts = [f"tabla nueva {t}" for t in d["added_tables"]] + [f"tabla retirada {t}" for t in d["removed_tables"]]
    parts += [f"{t}.{a} renombrada a {b}" for t, a, b in d["renamed_columns"]]
    parts += [f"columna nueva {c}" for c in d["added_columns"]] + [f"columna retirada {c}" for c in d["removed_columns"]]
    return "; ".join(parts) or "sin cambios"


# --- Verificación ----------------------------------------------------------------
def verify(conn, snap, schema):
    """Cada métrica se ejecuta (sin filas) y devuelve sus columnas; cada concepto y relación debe existir."""
    checks = []
    with conn.cursor() as cur:
        for name, m in snap["metrics"].items():
            cur.execute("SAVEPOINT m")
            try:
                cur.execute(f"SELECT * FROM ({m['sql']}) q LIMIT 0")
                checks.append({"kind": "metric", "name": name, "ok": True, "columns": [c.name for c in cur.description]})
                cur.execute("RELEASE SAVEPOINT m")
            except Exception as e:  # noqa: BLE001 - cualquier error de SQL es un fallo de verificación
                cur.execute("ROLLBACK TO SAVEPOINT m")
                checks.append({"kind": "metric", "name": name, "ok": False, "error": str(e).splitlines()[0]})
    conn.rollback()
    for name, c in snap["concepts"].items():
        checks.append({"kind": "concept", "name": name, "ok": c["source"] in schema,
                       **({} if c["source"] in schema else {"error": f"no existe {c['source']}"})})
    for r in snap["relationships"]:
        missing = [side for side in (r["from"], r["to"]) if side.rsplit(".", 1)[1] not in schema.get(side.rsplit(".", 1)[0], {})]
        checks.append({"kind": "relationship", "name": f"{r['from']} → {r['to']}", "ok": not missing,
                       **({"error": "no existe " + ", ".join(missing)} if missing else {})})
    return checks


def interface_breaks(old_checks, new_checks):
    """Métricas que siguen existiendo pero devuelven otras columnas: eso sí rompería a las aplicaciones."""
    old = {c["name"]: c.get("columns") for c in old_checks if c["kind"] == "metric" and c["ok"]}
    return [{"name": c["name"], "before": old[c["name"]], "after": c["columns"]}
            for c in new_checks if c["kind"] == "metric" and c["ok"] and c["name"] in old and old[c["name"]] != c["columns"]]


def propose_repairs(conn, snap, broken, renames):
    """Reescribe el SQL roto aplicando los renombrados detectados y comprueba que ejecuta."""
    out = []
    for name in broken:
        sql = snap["metrics"][name]["sql"]
        for table, old, new in renames:
            sql = re.sub(rf"\b{re.escape(old)}\b", new, sql)
        if sql == snap["metrics"][name]["sql"]:
            out.append({"name": name, "sql": None})
            continue
        probe = verify(conn, {"metrics": {name: {"sql": sql}}, "concepts": {}, "relationships": []}, {})[0]
        out.append({"name": name, "sql": sql, "ok": probe["ok"]})
    return out


def norm(sql):
    return re.sub(r"\s+", " ", sql or "").strip().lower()


# --- Pasos -----------------------------------------------------------------------
def step(name, status, detail="", **extra):
    print(f"  {ICON[status]} {name}: {detail}" if detail else f"  {ICON[status]} {name}")
    registry.event(name, status, detail, **extra)


def migrate(version, direction):
    """Aplica la migración de esa versión. None si la versión solo cambia conocimiento, no esquema."""
    files = sorted(MIGRATIONS.glob(f"{version}-*.{direction}.sql"))
    if not files:
        return None
    with admin() as conn:
        conn.execute(files[0].read_text())
    return files[0].name


def nvidia_client():
    """Cliente de NVIDIA si el laboratorio está arrancado; None si no."""
    try:
        import requests

        from lab_client import Client
        c = Client()
        requests.get(c.base, timeout=2)
        c.login()
        return c
    except Exception:  # noqa: BLE001 - sin NVIDIA el pipeline sigue con el registro local
        return None


def sync_nvidia(version, use_nvidia):
    if not use_nvidia:
        step("NVIDIA", "skip", "omitido (--no-nvidia)")
        return
    c = nvidia_client()
    if not c:
        step("NVIDIA", "skip", "NVIDIA no está arrancado: se publica solo en el registro local (make lab-start para el flujo completo)")
        return
    import time

    from adapter import apply
    subprocess.run(["sh", "scripts/lab.sh", "refresh"], cwd=ROOT, check=True)
    step("NVIDIA: reingesta", "ok", "la ingesta vuelve a leer el esquema")
    c.compile(timeout=1800)
    step("NVIDIA: borrador recompilado", "ok", "conceptos y relaciones de la estructura nueva")
    out = ROOT / "lab/knowledge" / f"{time.strftime('%Y%m%d-%H%M%S')}-v{version}"
    res = apply(c, version, certify=True, execute=True, directory=out)
    step("NVIDIA: curación aplicada y certificada", "ok", f"{res['applied']} operaciones; copia antes/después en {out.relative_to(ROOT)}")
    try:
        from bridges import run as load_bridges
        res = load_bridges(c, version, True, ROOT / "lab/knowledge" / f"{time.strftime('%Y%m%d-%H%M%S')}-bridges-v{version}")
        added = [b for b in res["bridges"] if b["action"] == "add"]
        failed = [b for b in res["bridges"] if b["action"] == "error"]
        step("NVIDIA: puentes entre sistemas", "warn" if failed else "ok",
             f"{len(added)} FK semánticas nuevas" + (f"; sin cargar: {'; '.join(b['bridge'] + ' (' + b['why'] + ')' for b in failed)}" if failed else ""))
    except Exception as e:  # noqa: BLE001 - los puentes no bloquean la publicación
        step("NVIDIA: puentes entre sistemas", "warn", f"no se pudieron cargar: {e}")


def export_ossie(version):
    try:
        import yaml
        from to_ossie import build
        with reader() as conn:
            doc = build(load_contract(), version, conn)
        path = ROOT / f"build/ossie/novaretail-v{version}.yaml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
        step("Ossie", "ok", f"exportado a {path.relative_to(ROOT)} para Snowflake y otras plataformas")
    except Exception as e:  # noqa: BLE001 - la exportación no bloquea la publicación
        step("Ossie", "warn", f"no se pudo exportar: {e}")


def check(version, schema, baseline=None):
    """Verifica la versión contra el esquema actual. Devuelve los checks, o None si no verifica."""
    snap = registry.snapshot(load_contract(), version)
    with reader() as conn:
        checks = verify(conn, snap, schema)
    failed = [c for c in checks if not c["ok"]]
    breaks = interface_breaks(baseline or [], checks)
    if failed or breaks:
        detail = "; ".join([f"{c['name']}: {c['error']}" for c in failed] +
                           [f"{b['name']} cambia sus columnas {b['before']} → {b['after']}" for b in breaks])
        step(f"Verificar {version}", "error", detail + ". No se publica: las aplicaciones siguen con la versión anterior")
        return None
    metrics = sum(c["kind"] == "metric" for c in checks)
    step(f"Verificar {version}", "ok",
         f"{metrics} métricas ejecutan y mantienen su interfaz; {len(checks) - metrics} conceptos y relaciones existen")
    return checks


def publish(version, schema, checks):
    registry.publish(version, schema, checks)
    step("Publicar", "ok", f"versión {version} en vigor; las aplicaciones la usan en su siguiente petición", version=version)


# --- Comandos --------------------------------------------------------------------
def cmd_publish(a):
    print(f"Publicar la versión {a.version}")
    with reader() as conn:
        schema = fingerprint(conn)
    checks = check(a.version, schema)
    if checks is None:
        return 1
    sync_nvidia(a.version, a.nvidia)
    publish(a.version, schema, checks)
    return 0


def cmd_change(a):
    current = registry.latest()
    if not current:
        raise SystemExit("No hay versión publicada. Empieza con: make app-publish VERSION=1.0.0")
    contract = load_contract()
    meta = next((v for v in contract["versions"] if v["version"] == a.version), None)
    if not meta or vt(a.version) <= vt(current["version"]):
        raise SystemExit(f"La versión {a.version} no existe o no es posterior a la publicada ({current['version']})")
    print(f"Cambio {current['version']} → {a.version}: {meta['change']}")
    registry.event("Inicio", "run", f"{current['version']} → {a.version}: {meta['change']}", version=current["version"])

    name = migrate(a.version, "up")
    step("Migrar la fuente", "ok", f"{name} aplicada" if name else "sin migración: esta versión solo cambia el conocimiento")

    with reader() as conn:
        schema = fingerprint(conn)
        d = diff_schema(current["schema"], schema)
        step("Detectar el cambio", "ok", describe_diff(d), diff=d)

        impact = [c for c in verify(conn, current, schema) if not c["ok"]]
        broken = [c["name"] for c in impact if c["kind"] == "metric"]
        if impact:
            step("Impacto en la versión publicada", "warn",
                 f"{len(impact)} elemento(s) de la versión {current['version']} ya no encajan con la fuente: " +
                 "; ".join(f"{c['name']} ({c['error']})" for c in impact))
        else:
            step("Impacto en la versión publicada", "ok", "nada de lo publicado se rompe")

        repairs = propose_repairs(conn, current, broken, d["renamed_columns"])
    target = registry.snapshot(contract, a.version)
    for r in repairs:
        if r["sql"] is None:
            step("Reparación automática", "warn", f"{r['name']}: sin propuesta; necesita curación humana")
            continue
        curated = target["metrics"].get(r["name"], {}).get("sql")
        same = norm(r["sql"]) == norm(curated)
        step("Reparación automática", "ok" if r["ok"] else "warn",
             f"{r['name']}: propuesta {'ejecuta' if r['ok'] else 'no ejecuta'}" +
             (f" y coincide con la revisión curada en {a.version}" if same else f"; la curada en {a.version} es distinta y es la que manda"))

    checks = check(a.version, schema, baseline=current.get("checks"))
    if checks is None:
        return 1
    gone = [n for n in current["metrics"] if n not in target["metrics"]]
    if gone:
        step("Métricas retiradas", "warn", ", ".join(gone) + ": estaban deprecadas; quien aún las use debe pasar a su sustituta")
    sync_nvidia(a.version, a.nvidia)
    publish(a.version, schema, checks)
    export_ossie(a.version)
    registry.event("Fin", "ok", f"la aplicación no ha cambiado; ahora usa la versión {a.version}", version=a.version)
    return 0


def cmd_rollback(a):
    current = registry.latest()
    if not current or current["version"] != a.version:
        raise SystemExit(f"La versión publicada no es {a.version}")
    older = sorted((v["version"] for v in load_contract()["versions"] if vt(v["version"]) < vt(a.version)), key=vt)
    previous = a.to or (older[-1] if older else None)
    if not previous:
        raise SystemExit("No hay versión anterior en el contrato")
    print(f"Deshacer {a.version} → {previous}")
    registry.event("Inicio", "run", f"marcha atrás {a.version} → {previous}", version=a.version)
    name = migrate(a.version, "down")
    step("Deshacer la migración", "ok", f"{name} aplicada" if name else "sin migración que deshacer")
    with reader() as conn:
        schema = fingerprint(conn)
    checks = check(previous, schema)
    if checks is None:
        return 1
    sync_nvidia(previous, a.nvidia)
    publish(previous, schema, checks)
    return 0


def cmd_reset(a):
    """Deshace versión a versión hasta la primera del contrato."""
    base = min((v["version"] for v in load_contract()["versions"]), key=vt)
    while (cur := registry.latest()) and cur["version"] != base:
        if cmd_rollback(argparse.Namespace(version=cur["version"], to=None, nvidia=a.nvidia)):
            return 1
    if not registry.latest():
        return cmd_publish(argparse.Namespace(version=base, nvidia=a.nvidia))
    return 0


def cmd_status(_):
    cur = registry.latest()
    print(json.dumps({"published": cur and {k: cur[k] for k in ("version", "published_at", "change", "previous")},
                      "events": registry.events(limit=12)}, indent=2, ensure_ascii=False))
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name, fn in (("publish", cmd_publish), ("change", cmd_change), ("rollback", cmd_rollback),
                     ("reset", cmd_reset), ("status", cmd_status)):
        s = sub.add_parser(name)
        s.set_defaults(fn=fn)
        if name in ("publish", "change", "rollback"):
            s.add_argument("--version", required=True)
        if name != "status":
            s.add_argument("--no-nvidia", dest="nvidia", action="store_false", help="no intentar sincronizar NVIDIA")
        if name == "rollback":
            s.add_argument("--to", default=None, help="versión a la que volver (por defecto, la anterior del contrato)")
    a = p.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
