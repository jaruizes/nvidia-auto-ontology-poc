"""Herramientas del caso 7 (ciclo de vida de la ontología).

  snapshot LABEL      Exporta Ossie y un inventario legible (términos, tablas, atributos SQL, certificación)
                      a lab/lifecycle/LABEL/.
  diff A B            Qué ha cambiado entre dos snapshots: términos nuevos o desaparecidos, descripciones
                      reescritas, certificaciones perdidas, métricas añadidas o eliminadas.
  drift [--version]   Compara NVIDIA en vivo con el contrato curado y con el esquema real de la base de datos:
                      curación sobrescrita, métricas rotas, deprecadas aún certificadas, términos huérfanos.
"""
import argparse
import json
import sys
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "enrichment"))
from adapter import at_version, latest_version, load_contract, managed_base  # noqa: E402

OUT = ROOT / "lab/lifecycle"


def inventory(client):
    terms = []
    for t in client.api("GET", "/api/terms").json()["terms"]:
        tid = quote(t["id"], safe="")
        details = client.data(f"/api/exploration/terms/{tid}/details")
        tables = sorted(f"{x['schema_name']}.{x['name']}" for x in details.get("tables", [])
                        if x.get("database_name") == "novaretail" and "REPRESENTS" in x.get("relationship_types", []))
        attrs = [{"name": a.get("name"), "expression": a.get("expression"), "certified": bool(a.get("certified"))}
                 for a in client.data(f"/api/terms/{tid}/sql-attributes")]
        terms.append({"id": t["id"], "name": t.get("name"), "description": t.get("description"),
                      "description_certified": bool(t.get("description_certified")), "certification": t.get("certification"),
                      "tags": [x.get("name") for x in t.get("tags") or []], "tables": tables,
                      "sql_attributes": sorted(attrs, key=lambda a: a["name"] or "")})
    return sorted(terms, key=lambda t: (t["tables"], t["name"] or ""))


def snapshot(client, label):
    target = OUT / label
    target.mkdir(parents=True, exist_ok=False, mode=0o700)
    (target / "ossie.zip").write_bytes(client.export_bytes())
    inv = inventory(client)
    (target / "inventory.json").write_text(json.dumps(inv, indent=2, ensure_ascii=False) + "\n")
    return {"snapshot": str(target.relative_to(ROOT)), "terms": len(inv),
            "certified_terms": sum(t["description_certified"] for t in inv),
            "sql_attributes": sum(len(t["sql_attributes"]) for t in inv)}


def key(term):
    """Un término se identifica por la tabla que representa (los nombres los genera el LLM y pueden cambiar)."""
    return ",".join(term["tables"]) or "name:" + (term["name"] or term["id"])


def diff(a, b):
    left, right = {key(t): t for t in a}, {key(t): t for t in b}
    changes = {"added_terms": sorted(set(right) - set(left)), "removed_terms": sorted(set(left) - set(right)),
               "renamed": [], "description_changed": [], "certification_lost": [], "certification_gained": [],
               "sql_attributes_added": [], "sql_attributes_removed": []}
    for k in sorted(set(left) & set(right)):
        x, y = left[k], right[k]
        if x["name"] != y["name"]:
            changes["renamed"].append({"table": k, "from": x["name"], "to": y["name"]})
        if x["description"] != y["description"]:
            changes["description_changed"].append({"table": k, "term": y["name"]})
        if x["description_certified"] and not y["description_certified"]:
            changes["certification_lost"].append(k)
        if y["description_certified"] and not x["description_certified"]:
            changes["certification_gained"].append(k)
        xa, ya = {s["name"] for s in x["sql_attributes"]}, {s["name"] for s in y["sql_attributes"]}
        changes["sql_attributes_added"] += [f"{k}: {n}" for n in sorted(ya - xa)]
        changes["sql_attributes_removed"] += [f"{k}: {n}" for n in sorted(xa - ya)]
    return changes


def source_tables():
    from case import connect

    with connect() as conn, conn.cursor() as cur:
        cur.execute("""SELECT table_schema || '.' || table_name FROM information_schema.tables
                       WHERE table_schema IN ('crm','ecommerce','pos','finance','inventory','marketing')""")
        return {r[0] for r in cur.fetchall()}


def drift(client, version, inv=None, tables=None):
    """Hallazgos de deriva entre NVIDIA, el contrato y la fuente. Cada hallazgo dice qué hacer."""
    view = at_version(load_contract(), version)
    inv = inv if inv is not None else inventory(client)
    tables = tables if tables is not None else source_tables()
    by_table = {}
    for t in inv:
        for table in t["tables"]:
            by_table.setdefault(table, []).append(t)
    findings = []

    def add(kind, target, action):
        findings.append({"kind": kind, "target": target, "action": action})

    for status, c in view["concepts"]:
        terms = by_table.get(c["source"], [])
        if status == "retired":
            if terms:
                add("retired_still_present", c["source"], "El concepto está retirado en el contrato pero NVIDIA aún lo representa; recompila o revisa.")
            continue
        if not terms:
            add("missing_term", c["source"], "No hay término para esta tabla: compila (make lab-compile) antes de curar.")
        elif all(t["description"] != c["description"] and not (t["description"] or "").endswith(c["description"]) for t in terms):
            add("curation_overwritten", c["source"], "La descripción no es la curada: la compilación la ha reescrito o falta aplicar el contrato.")
    for status, m in view["metrics"]:
        live = [a for t in by_table.get(m["source"], []) for a in t["sql_attributes"] if managed_base(a["name"]) == m["name"]]
        if status == "retired":
            if live:
                add("retired_still_present", m["name"], "Métrica retirada que sigue en NVIDIA: aplica el contrato.")
            continue
        if not live:
            add("missing_metric", m["name"], "Métrica curada ausente: aplica el contrato.")
            continue
        if live[0]["expression"] != m["sql"]:
            add("metric_sql_outdated", m["name"], "El SQL en NVIDIA no es el de esta versión del contrato.")
        if status == "deprecated" and live[0]["certified"]:
            add("deprecated_still_certified", m["name"], "Una métrica deprecada no debe seguir certificada.")
        if client is not None and status != "retired":
            try:
                client.api("POST", "/api/sql-attributes/validate", json={"expression": live[0]["expression"], "term_id": by_table[m["source"]][0]["id"]})
            except Exception as exc:
                add("metric_sql_broken", m["name"], f"El SQL ya no valida contra el catálogo ({exc}). ¿Cambio de esquema?")
    for table, terms in sorted(by_table.items()):
        if table not in tables:
            add("orphan_term", table, "NVIDIA representa una tabla que ya no existe en la fuente.")
    for table in sorted(tables - set(by_table)):
        add("uncovered_table", table, "Tabla de la fuente sin término: compila.")
    return {"version": version, "findings": findings, "ok": not findings}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="action", required=True)
    s = sub.add_parser("snapshot")
    s.add_argument("label")
    d = sub.add_parser("diff")
    d.add_argument("a")
    d.add_argument("b")
    r = sub.add_parser("drift")
    r.add_argument("--version", default=None)
    a = p.parse_args()
    if a.action == "diff":
        load = lambda label: json.loads((OUT / label / "inventory.json").read_text())
        result = diff(load(a.a), load(a.b))
    else:
        from lab_client import Client

        client = Client()
        client.login()
        if a.action == "snapshot":
            result = snapshot(client, a.label)
        else:
            result = drift(client, a.version or latest_version(load_contract()))
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
