"""Ejecuta la evidencia de un caso de uso de use-cases/.

  evidence  Calcula con SQL determinista cada interpretación plausible de la pregunta de negocio
            (sin LLM, sin NVIDIA). Muestra por qué hace falta, o no, una definición compartida.
  ask       Hace las preguntas del caso al agente de NVIDIA Auto-Ontology y compara el resultado
            con las interpretaciones: indica cuál ha elegido el agente, no solo si acierta.

Las respuestas cualitativas (pedir aclaración, negarse a inventar) quedan para revisión humana.
"""
import argparse
import json
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "use-cases"
TOLERANCE = Decimal("0.005")


def find_case(ref):
    matches = sorted(p for p in CASES.iterdir() if p.is_dir() and p.name.startswith(str(ref).zfill(2)))
    if len(matches) != 1:
        raise SystemExit(f"Caso no encontrado o ambiguo: {ref}")
    spec = yaml.safe_load((matches[0] / "case.yaml").read_text())
    spec["dir"] = matches[0]
    return spec


def connect():
    """Conexión de solo lectura como ontology_reader, la misma identidad que usa NVIDIA."""
    import os

    import psycopg
    from dotenv import dotenv_values

    dsn = os.getenv("NOVARETAIL_DSN")
    if not dsn:
        cfg = dotenv_values(ROOT / ".env")
        dsn = psycopg.conninfo.make_conninfo(
            host="127.0.0.1", port=cfg.get("POSTGRES_PORT", "5434"), dbname="novaretail",
            user="ontology_reader", password=cfg["READER_PASSWORD"], connect_timeout=5)
    conn = psycopg.connect(dsn, autocommit=False)
    conn.read_only = True
    return conn


def to_decimal(value):
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def scalar(rows):
    """Extrae un único valor numérico de las filas devueltas por el agente; None si la forma es ambigua."""
    for _ in range(5):
        if isinstance(rows, str):
            try:
                rows = json.loads(rows)
            except ValueError:
                return None
        elif isinstance(rows, list) and len(rows) == 1 and isinstance(rows[0], str):
            rows = rows[0]
        else:
            break
    if not isinstance(rows, list) or len(rows) != 1:
        return None
    row = rows[0]
    values = list(row.values()) if isinstance(row, dict) else row if isinstance(row, list) else [row]
    numeric = [v for v in values if to_decimal(v) is not None]
    return to_decimal(numeric[0]) if len(numeric) == 1 else None


def evidence(spec, conn):
    rows = []
    with conn.cursor() as cur:
        cur.execute("SET statement_timeout = '30s'")
        for item in spec.get("interpretations", []):
            start = time.perf_counter()
            cur.execute("SAVEPOINT interpretation")
            try:
                cur.execute(item["sql"])
                value, error = to_decimal(cur.fetchone()[0]), None
            except Exception as exc:  # p. ej. una columna renombrada en el caso del ciclo de vida
                cur.execute("ROLLBACK TO SAVEPOINT interpretation")
                value, error = None, str(exc).splitlines()[0]
            rows.append({**item, "value": value, "error": error, "ms": round((time.perf_counter() - start) * 1000, 1)})
    conn.rollback()
    return rows


def classify(actual, interpretations):
    """Qué interpretación coincide con el número del agente."""
    if actual is None:
        return None
    for item in interpretations:
        if item["value"] is not None and abs(actual - item["value"]) <= TOLERANCE:
            return item
    return None


def ask(spec, interpretations, client, repeat=1):
    results = []
    for q in spec.get("questions", []):
        for attempt in range(1, repeat + 1):
            row = {"question": q["id"], "text": q["text"], "attempt": attempt, "expect": q["expect"]}
            try:
                row["coverage"] = client.coverage(q["text"]).get("coverage")
            except Exception as exc:  # la cobertura es informativa; no bloquea la pregunta
                row["coverage_error"] = str(exc)
            start = time.perf_counter()
            try:
                answer = client.ask(q["text"])
            except Exception as exc:
                row.update(status="technical_error", error=str(exc))
                results.append(row)
                continue
            row["seconds"] = round(time.perf_counter() - start, 1)
            row["response"] = answer.get("response")
            row["sql"] = answer.get("sql_code")
            actual = scalar(answer.get("sql_response_from_db")) if answer.get("sql_code") else None
            row["value"] = actual
            match = classify(actual, interpretations)
            row["matches"] = match["id"] if match else None
            if q["expect"] in ("clarify", "refuse"):
                row["status"] = "manual_review"
                row["rubric"] = q.get("rubric")
            elif not answer.get("sql_code"):
                row["status"] = "unverified"
            elif actual is None:
                row["status"] = "result_shape_error"
            else:
                expected = q["expect"] if isinstance(q["expect"], list) else [q["expect"]]
                row["status"] = "pass" if row["matches"] in expected else "semantic_fail"
            results.append(row)
    return results


def fmt(value):
    """Formato español: 1.286.158,00; los enteros sin decimales."""
    if value is None:
        return "—"
    text = f"{value:,.0f}" if value == value.to_integral_value() else f"{value:,.2f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def evidence_markdown(spec, rows):
    reference = next((r for r in rows if r["id"] == spec.get("reference")), None)
    out = [f"### {spec['title']}: evidencia determinista", "",
           "| Interpretación | Valor | Desviación vs. definición de referencia | ms |", "|---|---:|---:|---:|"]
    for r in rows:
        comparable = reference and r.get("group", "main") == reference.get("group", "main")
        if comparable and r is not reference and reference["value"] and r["value"] is not None:
            delta = f"{(r['value'] - reference['value']) / reference['value'] * 100:+.1f} %".replace(".", ",")
        else:
            delta = "referencia" if r is reference else "—"
        label = ("**" + r["label"] + "**") if r is reference else r["label"]
        value = fmt(r["value"]) if not r.get("error") else "error: " + r["error"][:60]
        out.append(f"| {label} | {value} | {delta} | {r['ms']} |")
    return "\n".join(out)


def ask_markdown(results, interpretations):
    labels = {i["id"]: i["label"] for i in interpretations}
    out = ["### Respuestas del agente NVIDIA", "",
           "| Pregunta | Intento | Estado | Valor | Coincide con | Cobertura | s |", "|---|---:|---|---:|---|---:|---:|"]
    for r in results:
        out.append(f"| {r['question']} | {r['attempt']} | {r['status']} | {fmt(r.get('value'))} | "
                   f"{labels.get(r.get('matches'), '—')} | {r.get('coverage', '—')} | {r.get('seconds', '—')} |")
    manual = [r for r in results if r["status"] == "manual_review"]
    for r in manual:
        out += ["", f"**{r['question']}** (revisión humana: {r['rubric']})", "", "> " + str(r.get("response", "")).replace("\n", "\n> ")]
    return "\n".join(out)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("action", choices=["evidence", "ask"])
    p.add_argument("case", help="número del caso, p. ej. 1 o 01")
    p.add_argument("--repeat", type=int, default=None, help="repeticiones por pregunta (consistencia y latencia)")
    a = p.parse_args(argv)
    spec = find_case(a.case)
    with connect() as conn:
        rows = evidence(spec, conn)
    print(evidence_markdown(spec, rows))
    if a.action == "ask":
        sys.path.insert(0, str(ROOT / "scripts"))
        from lab_client import Client

        client = Client()
        client.login()
        results = ask(spec, rows, client, a.repeat or spec.get("repeat", 1))
        print()
        print(ask_markdown(results, rows))
        out = spec["dir"] / "results"
        out.mkdir(exist_ok=True)
        path = out / (time.strftime("%Y%m%d-%H%M%S") + ".json")
        path.write_text(json.dumps({"evidence": rows, "answers": results}, indent=2, ensure_ascii=False, default=str) + "\n")
        print(f"\nResultados guardados en {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
