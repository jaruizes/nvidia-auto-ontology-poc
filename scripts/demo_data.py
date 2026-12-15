"""Genera applications/demo/data.json: todo lo que la demo visual necesita, en un único fichero.

- Casos: título, veredicto, evidencia SQL (se recalcula si hay base de datos) y la última respuesta
  guardada del agente de NVIDIA (use-cases/NN/results/*.json), si existe.
- Ontología: contrato curado completo + metadatos del esquema (tablas, columnas, FK) para el grafo.
- Ossie: el informe de ida y vuelta del caso 8, si se ha ejecutado.

Sin base de datos ni NVIDIA, conserva lo que ya hubiera en data.json, así la demo funciona en cualquier sitio.
"""
import argparse
import json
import re
import sys
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
from adapter import load_contract  # noqa: E402
from case import CASES, evidence  # noqa: E402

OUT = ROOT / "applications/demo/data.json"
SCHEMAS = ("crm", "ecommerce", "pos", "finance", "inventory", "marketing")


def plain(value):
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list):
        return [plain(v) for v in value]
    return value


def readme_summary(path):
    text = path.read_text()
    title = text.splitlines()[0].lstrip("# ").strip()
    header = re.search(r"^\*\*.+$", text, re.M)
    fields = dict(re.findall(r"\*\*([^:*]+):\*\* ([^·\n]+)", header.group(0))) if header else {}
    verdict = fields.get("Veredicto", "").strip()
    mark = "yes" if verdict.startswith("✅") else "no" if verdict.startswith("❌") else "partial"
    context = re.search(r"## Contexto\n\n(.+?)\n\n", text, re.S)
    return {"title": title, "owner": fields.get("Responsable", fields.get("Responsables", "")).strip(),
            "problem": fields.get("Problema", fields.get("Pregunta", "")).strip(),
            "verdict": verdict.lstrip("✅❌⚠️ ").strip(), "mark": mark,
            "context": context.group(1).strip() if context else ""}


def latest_answers(case_dir):
    files = sorted((case_dir / "results").glob("*.json")) if (case_dir / "results").exists() else []
    if not files:
        return None
    data = json.loads(files[-1].read_text())
    return {"file": files[-1].name, "answers": data.get("answers", [])}


def schema_metadata(conn):
    with conn.cursor() as cur:
        cur.execute("""SELECT table_schema, table_name, column_name FROM information_schema.columns
                       WHERE table_schema = ANY(%s) ORDER BY table_schema, table_name, ordinal_position""", (list(SCHEMAS),))
        tables = {}
        for schema, table, column in cur.fetchall():
            tables.setdefault(f"{schema}.{table}", []).append(column)
        cur.execute("""SELECT con.conrelid::regclass::text, con.confrelid::regclass::text FROM pg_constraint con
                       WHERE con.contype = 'f' AND connamespace::regnamespace::text = ANY(%s)""", (list(SCHEMAS),))
        fks = sorted({(a, b) for a, b in cur.fetchall()})
    conn.rollback()
    return {"tables": tables, "foreign_keys": [list(x) for x in fks]}


def ossie_report():
    out = ROOT / "build/ossie"
    if not (out / "roundtrip.snowflake.yaml").exists():
        return None
    from ossie_compare import compare

    original = yaml.safe_load((out / "novaretail.yaml").read_text())
    result = {"source": original.get("name")}
    for key, label in (("snowflake", "Snowflake Cortex Analyst"), ("nvidia", "NVIDIA Auto-Ontology")):
        path = out / f"roundtrip.{key}.yaml"
        if path.exists():
            rows, lost = compare(original, yaml.safe_load(path.read_text()))
            result[key] = {"label": label, "rows": rows, "lost_metrics": lost}
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--no-db", action="store_true", help="no recalcula la evidencia ni el esquema")
    a = p.parse_args()
    previous = json.loads(OUT.read_text()) if OUT.exists() else {}
    prev_cases = {c["id"]: c for c in previous.get("cases", [])}
    conn = None
    if not a.no_db:
        try:
            from case import connect

            conn = connect()
        except Exception as exc:  # sin base de datos: se reutiliza lo anterior
            print(f"Sin base de datos ({str(exc).splitlines()[0]}); se conserva la evidencia previa.")

    cases = []
    for d in sorted(p for p in CASES.iterdir() if p.is_dir()):
        item = {"id": d.name, **readme_summary(d / "README.md")}
        spec_path = d / "case.yaml"
        if spec_path.exists():
            spec = yaml.safe_load(spec_path.read_text())
            item["reference"] = spec.get("reference")
            item["questions"] = spec.get("questions", [])
            if conn is not None:
                rows = evidence(spec, conn)
                item["evidence"] = [{k: r.get(k) for k in ("id", "label", "group", "value", "error", "ms")} for r in rows]
            else:
                item["evidence"] = prev_cases.get(d.name, {}).get("evidence", [])
        item["agent"] = latest_answers(d) or prev_cases.get(d.name, {}).get("agent")
        cases.append(item)

    data = {
        "generated_from": "make demo-data",
        "cases": cases,
        "contract": load_contract(),
        "schema": schema_metadata(conn) if conn is not None else previous.get("schema"),
        "ossie": ossie_report() or previous.get("ossie"),
    }
    if conn is not None:
        conn.close()
    OUT.write_text(json.dumps(plain(data), indent=1, ensure_ascii=False, default=str) + "\n")
    print(f"{OUT.relative_to(ROOT)}: {len(cases)} casos, "
          f"{sum(1 for c in cases if c.get('agent'))} con respuestas del agente, ossie={'sí' if data['ossie'] else 'no'}")


if __name__ == "__main__":
    main()
