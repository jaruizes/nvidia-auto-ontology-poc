"""Compara un modelo Ossie original con su ida y vuelta por otra plataforma y dice qué sobrevive.

  python scripts/ossie_compare.py original.yaml roundtrip.yaml [--label Snowflake] [--excluded N]

Cuenta, por tipo de elemento, cuántos llegan intactos, cuántos cambian y cuántos se pierden.
`--excluded` anota datasets que ni siquiera se pudieron enviar a la plataforma.
"""
import argparse
import re
from pathlib import Path

import yaml

GOVERNANCE = "NOVARETAIL_GOVERNANCE"


def norm_source(source):
    return re.sub(r'["`]', "", str(source)).lower()


def norm_expr(expr):
    return re.sub(r"\s+", " ", str(expr or "")).strip().lower()


def has_governance(item):
    return any(e.get("vendor_name") == GOVERNANCE for e in item.get("nonportable_extensions") or [])


def synonyms(item):
    ai = item.get("ai_context")
    return set(ai.get("synonyms", [])) if isinstance(ai, dict) else set()


def expression(metric):
    """(sql portable o None, expresión efectiva)"""
    e = metric.get("expression") or {}
    dialects = e.get("nonportable_dialects") or []
    return e.get("sql"), e.get("sql") or (dialects[0]["expression"] if dialects else None)


def all_metrics(doc):
    out = {}
    for m in doc.get("metrics") or []:
        out[m["name"]] = m
    for ds in doc.get("datasets") or []:
        for m in ds.get("metrics") or []:
            out[f"{ds['name']}.{m['name']}"] = m
    return out


def find_metric(name, metrics):
    if name in metrics:
        return metrics[name]
    if name.replace(".", "_") in metrics:  # métrica de dataset elevada al modelo con prefijo
        return metrics[name.replace(".", "_")]
    short = name.split(".")[-1]
    candidates = [k for k in metrics if k.split(".")[-1] in (short, name.replace(".", "_"))]
    return metrics[candidates[0]] if len(candidates) == 1 else None


def compare(original, roundtrip):
    rows = []

    def row(element, total, intact, changed, lost, notes):
        rows.append({"element": element, "total": total, "intact": intact, "changed": changed, "lost": lost, "notes": notes})

    src = {norm_source(d["source"]): d for d in original["datasets"]}
    dst = {norm_source(d["source"]): d for d in roundtrip.get("datasets") or []}
    kept = [k for k in src if k in dst]
    row("Datasets", len(src), len(kept), 0, len(src) - len(kept), "")
    desc = [k for k in kept if src[k].get("description")]
    row("Descripción de dataset", len(desc), sum(src[k]["description"] == dst[k].get("description") for k in desc), 0,
        sum(not dst[k].get("description") for k in desc), "")
    syn = [k for k in kept if synonyms(src[k])]
    row("Sinónimos (ai_context)", len(syn), sum(synonyms(src[k]) <= synonyms(dst[k]) for k in syn), 0,
        sum(not synonyms(src[k]) & synonyms(dst[k]) for k in syn), "")
    gov = [k for k in kept if has_governance(src[k])]
    row("Gobierno (versión, estado, responsable)", len(gov), sum(has_governance(dst[k]) for k in gov), 0,
        sum(not has_governance(dst[k]) for k in gov), "nonportable_extensions")
    fields = [(k, f) for k in kept for f in src[k].get("fields") or []]
    dst_fields = {(k, f["name"].lower()): f for k in kept for f in dst[k].get("fields") or []}
    row("Campos", len(fields), sum((k, f["name"].lower()) in dst_fields for k, f in fields), 0,
        sum((k, f["name"].lower()) not in dst_fields for k, f in fields), "")
    fdesc = [(k, f) for k, f in fields if f.get("description")]
    row("Descripción de campo", len(fdesc), sum((dst_fields.get((k, f["name"].lower())) or {}).get("description") == f["description"] for k, f in fdesc),
        0, sum(not (dst_fields.get((k, f["name"].lower())) or {}).get("description") for k, f in fdesc), "")

    def rel_key(r, doc):
        names = {d["name"]: norm_source(d["source"]) for d in doc["datasets"]}
        ends = sorted([(names.get(r["from"]), tuple(c.lower() for c in r["from_columns"])),
                       (names.get(r["to"]), tuple(c.lower() for c in r["to_columns"]))])
        return tuple(ends)

    rk = {rel_key(r, original): r for r in original.get("relationships") or []}
    dk = {rel_key(r, roundtrip): r for r in roundtrip.get("relationships") or []}
    row("Relaciones", len(rk), sum(k in dk for k in rk), 0, sum(k not in dk for k in rk), "")
    curated = [k for k, r in rk.items() if r.get("ai_context")]
    row("Instrucciones de relación curada", len(curated), sum(bool((dk.get(k) or {}).get("ai_context")) for k in curated), 0,
        sum(not (dk.get(k) or {}).get("ai_context") for k in curated), "")

    om, dm = all_metrics(original), all_metrics(roundtrip)
    found = {n: find_metric(n, dm) for n in om}
    present = [n for n, m in found.items() if m]
    portable = sum(bool(expression(found[n])[0]) for n in present)
    same = sum(bool(expression(found[n])[0]) and norm_expr(expression(om[n])[1]) == norm_expr(expression(found[n])[1]) for n in present)
    lost_names = {n.split(".")[-1] for n in om if not found[n]}
    broken = [n for n in present if any(re.search(r"\b" + re.escape(x) + r"\b", expression(found[n])[1] or "") for x in lost_names)]
    note = f"{portable} de {len(present)} conservan la expresión portable (`sql`)"
    if broken:
        note += "; rotas porque dependen de una métrica perdida: " + ", ".join(f"`{b}`" for b in broken)
    row("Métricas", len(om), same, len(present) - same, len(om) - len(present), note)
    mgov = [n for n in om if has_governance(om[n])]
    row("Gobierno de métricas (deprecación, sustituta)", len(mgov), sum(bool(found[n]) and has_governance(found[n]) for n in mgov), 0,
        sum(not (found[n] and has_governance(found[n])) for n in mgov), "")
    model_ai = bool(original.get("ai_context"))
    row("Instrucciones del modelo (ai_context)", int(model_ai), int(model_ai and original.get("ai_context") == roundtrip.get("ai_context")), 0,
        int(model_ai and not roundtrip.get("ai_context")), "")
    lost_metrics = [n for n in om if not found[n]]
    return rows, lost_metrics


def markdown(rows, label, lost_metrics, excluded=0):
    out = [f"#### Ida y vuelta por {label}", "", "Intacto: llega igual y sigue siendo portable. Cambia: llega, pero reescrito o como dialecto propietario.", "",
           "| Elemento | Total | Intacto | Cambia | Se pierde | Nota |", "|---|---:|---:|---:|---:|---|"]
    for r in rows:
        out.append(f"| {r['element']} | {r['total']} | {r['intact']} | {r['changed']} | {r['lost']} | {r['notes']} |")
    if excluded:
        out.append(f"\n{excluded} datasets definidos por consulta no se pudieron enviar a {label} (no son tablas físicas).")
    if lost_metrics:
        out.append("\nMétricas perdidas: " + ", ".join(f"`{m}`" for m in lost_metrics))
    return "\n".join(out)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("original", type=Path)
    p.add_argument("roundtrip", type=Path)
    p.add_argument("--label", default="la plataforma")
    p.add_argument("--excluded", type=int, default=0)
    a = p.parse_args()
    rows, lost = compare(yaml.safe_load(a.original.read_text()), yaml.safe_load(a.roundtrip.read_text()))
    print(markdown(rows, a.label, lost, a.excluded))


if __name__ == "__main__":
    main()
