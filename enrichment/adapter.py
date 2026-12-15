"""Aplica el contrato de conocimiento curado (knowledge/curated/novaretail.json) a NVIDIA Auto-Ontology.

El contrato es la fuente de verdad versionada en Git. Cada elemento tiene un ciclo de vida:

  since          versión en la que nace
  revisions      cambios de descripción o SQL en versiones posteriores
  deprecated_in  se mantiene visible pero marcado, sin certificar y con la etiqueta `deprecated`
  retired_in     se elimina de NVIDIA (atributos SQL) o deja de gestionarse (conceptos)

NVIDIA v1.4.0 no tiene un estado nativo de "deprecado": se modela con nombre, descripción,
certificación y etiquetas, todo a través de la API pública. No se escribe en tablas internas.
"""
import hashlib
import json
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "knowledge/curated/novaretail.json"
PREFIX = "NovaRetail"
DEPRECATED_TAG = "deprecated"


def load_contract(path=CONTRACT):
    return json.loads(Path(path).read_text())


def vt(version):
    return tuple(int(x) for x in version.split("."))


def latest_version(contract):
    return max((v["version"] for v in contract["versions"]), key=vt)


def state(item, version):
    """absent | active | deprecated | retired en la versión indicada."""
    if vt(version) < vt(item["since"]):
        return "absent"
    if item.get("retired_in") and vt(version) >= vt(item["retired_in"]):
        return "retired"
    if item.get("deprecated_in") and vt(version) >= vt(item["deprecated_in"]):
        return "deprecated"
    return "active"


def resolved(item, version):
    """El elemento con las revisiones aplicables a esa versión."""
    result = {k: v for k, v in item.items() if k != "revisions"}
    for rev in sorted(item.get("revisions", []), key=lambda r: vt(r["version"])):
        if vt(rev["version"]) <= vt(version):
            result.update({k: v for k, v in rev.items() if k != "version"})
    return result


def at_version(contract, version):
    """Vista del contrato en una versión: {tipo: [(estado, elemento)]}, sin los ausentes."""
    if version not in {v["version"] for v in contract["versions"]}:
        raise ValueError("Versión desconocida en el contrato: " + version)
    view = {}
    for kind in ("concepts", "attributes", "metrics", "relationships"):
        view[kind] = [(state(i, version), resolved(i, version)) for i in contract[kind] if state(i, version) != "absent"]
    return view


def metric_name(metric, status, version):
    if status == "deprecated":
        return f"{PREFIX} [DEPRECATED {metric['deprecated_in']}]: {metric['name']}"
    return f"{PREFIX}: {metric['name']}"


def metric_description(metric, status, contract):
    if status != "deprecated":
        return metric["description"]
    replacement = next((m["name"] for m in contract["metrics"] if m["id"] == metric.get("replaced_by")), None)
    note = f"DEPRECATED in {metric['deprecated_in']}"
    if replacement:
        note += f": use '{replacement}' instead"
    if metric.get("retired_in"):
        note += f". Will be removed in {metric['retired_in']}"
    return note + ". " + metric["description"]


def managed_base(name):
    """'NovaRetail: X' o 'NovaRetail [DEPRECATED 1.2.0]: X' -> 'X'."""
    if not name or not name.startswith(PREFIX) or ": " not in name:
        return None
    return name.split(": ", 1)[1]


def resolve_terms(client, sources):
    """Tabla física -> id del término NVIDIA que la representa. Falla ante ambigüedad o ausencia."""
    found = {}
    for term in client.api("GET", "/api/terms").json()["terms"]:
        tid = quote(term["id"], safe="")
        for table in client.data(f"/api/exploration/terms/{tid}/details")["tables"]:
            if table.get("database_name") != "novaretail" or "REPRESENTS" not in table.get("relationship_types", []):
                continue
            key = f"{table['schema_name']}.{table['name']}"
            if key in sources:
                if key in found and found[key] != tid:
                    raise ValueError("Término ambiguo: " + key)
                found[key] = tid
    missing = set(sources) - set(found)
    if missing:
        raise ValueError("Tablas sin término en NVIDIA (¿falta compilar?): " + str(sorted(missing)))
    return found


def plan(client, version, certify=False, contract=None):
    """Lista de operaciones (método, ruta, payload, motivo) para llevar NVIDIA a la versión indicada."""
    contract = contract or load_contract()
    view = at_version(contract, version)
    live = lambda kind: [(s, i) for s, i in view[kind] if s != "retired"]
    sources = {i["source"] for kind in ("concepts", "attributes") for _, i in live(kind)}
    sources |= {i["source"] for _, i in view["metrics"]}
    ids = resolve_terms(client, sources)
    ops = []

    for status, c in live("concepts"):
        path = f"/api/terms/{ids[c['source']]}"
        old = client.data(path)
        description = c["description"] if status == "active" else f"DEPRECATED: {c['description']}"
        wanted = {"description": description, "description_certified": certify and status == "active"}
        if any(old.get(k) != v for k, v in wanted.items()):
            ops.append(("PATCH", path, wanted, f"concepto {c['name']} ({status})"))

    for status, a in live("attributes"):
        path = f"/api/terms/{ids[a['source']]}/column-attributes"
        rows = client.data(path)
        matches = [r for r in rows if r.get("source_column") == a["column"] or (r.get("primary_column") or {}).get("name") == a["column"]]
        if len(matches) != 1:
            raise ValueError(f"Atributo no resuelto de forma única: {a['source']}.{a['column']}")
        old = matches[0]
        wanted = {"name": a["name"], "description": a["description"], "certified": certify and status == "active"}
        if any(old.get(k) != v for k, v in wanted.items()):
            ops.append(("PATCH", path + "/" + quote(old["id"], safe=""), wanted, f"atributo {a['name']}"))

    for status, m in view["metrics"]:
        tid = ids[m["source"]]
        rows = client.data(f"/api/terms/{tid}/sql-attributes")
        matches = [r for r in rows if managed_base(r.get("name")) == m["name"]]
        if len(matches) > 1:
            raise ValueError("Métrica gestionada duplicada: " + m["name"])
        old = matches[0] if matches else None
        label = f"métrica {m['name']} ({status})"
        if status == "retired":
            if old:
                ops.append(("DELETE", "/api/sql-attributes/" + quote(old["id"], safe=""), None, label))
            continue
        if status == "deprecated" and not old:
            continue  # nunca se crea algo ya deprecado
        body = {"name": metric_name(m, status, version), "description": metric_description(m, status, contract),
                "expression": m["sql"], "term_id": tid, "source": "manual"}
        if not old:
            ops.append(("POST", "/api/sql-attributes", body, label))
        elif any(old.get(k) != body[k] for k in ("name", "description", "expression")):
            ops.append(("PUT", "/api/sql-attributes/" + quote(old["id"], safe=""), body, label))
        certified = certify and status == "active"
        if not old or old.get("certified") != certified:
            ops.append(("CERTIFY", m["name"], {"term_id": tid, "certified": certified}, label))
        if status == "deprecated":
            ops.append(("TAG", m["name"], {"term_id": tid, "tag": DEPRECATED_TAG}, label))
    return ops


def _managed_id(client, term_id, name):
    rows = client.data(f"/api/terms/{term_id}/sql-attributes")
    found = [r["id"] for r in rows if managed_base(r.get("name")) == name]
    if len(found) != 1:
        raise ValueError("No se encuentra la métrica recién escrita: " + name)
    return found[0]


def apply(client, version, certify=False, execute=False, directory=None, contract_path=CONTRACT):
    """Sin execute solo devuelve el plan. Con execute: exporta antes, congela compilación, aplica y exporta después."""
    contract = load_contract(contract_path)
    if client.status().get("running"):
        raise RuntimeError("Espera a que termine la compilación")
    ops = plan(client, version, certify, contract)
    summary = [{"op": o[0], "target": o[1], "why": o[3]} for o in ops]
    if not execute:
        return {"version": version, "certify": certify, "operations": summary,
                "relationships": "Se documentan en descripciones y SQL puente; v1.4.0 no expone edición de aristas nativas"}
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)

    def export(name):
        p = directory / name
        p.write_bytes(client.export_bytes())
        p.chmod(0o600)

    export("before.zip")
    # Una recompilación programada podría reescribir lo curado: se congela y se reactiva a mano.
    client.set_compilation(False)
    journal = []
    for method, target, payload, why in ops:
        if method in ("POST", "PUT"):
            client.api("POST", "/api/sql-attributes/validate", json={"expression": payload["expression"], "term_id": payload["term_id"]})
            client.api(method, target, json=payload)
        elif method == "CERTIFY":
            attr = _managed_id(client, payload["term_id"], target)
            client.api("PATCH", "/api/sql-attributes/" + quote(attr, safe=""), json={"certified": payload["certified"]})
        elif method == "TAG":
            client.tag(payload["tag"], "sql_attribute", _managed_id(client, payload["term_id"], target))
        else:
            client.api(method, target, json=payload) if payload is not None else client.api(method, target)
        journal.append({"op": method, "target": target, "why": why})
        (directory / "journal.json").write_text(json.dumps(journal, indent=2, ensure_ascii=False))
    export("after.zip")
    result = {"version": version, "certified": certify, "applied": len(journal),
              "contract_sha256": hashlib.sha256(Path(contract_path).read_bytes()).hexdigest(), "native_edges_created": 0}
    (directory / "manifest.json").write_text(json.dumps(result, indent=2))
    return result
