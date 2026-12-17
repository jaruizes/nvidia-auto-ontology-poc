"""Carga en NVIDIA los puentes curados entre sistemas (sección `relationships` del contrato).

NVIDIA dibuja una arista entre dos términos cuando una columna tiene una FK semántica hacia un
atributo de columna de otro término, y su agente usa esas mismas FK para decidir los joins. Las
infiere al compilar, pero en NovaRetail no encuentra los puentes entre sistemas (tarjeta de
fidelización, usuario web, SKU…): por eso el grafo queda en islas.

La API de v1.4.0 no tiene un endpoint para crear una FK semántica suelta, pero sí importa modelos
completos (`/api/model/import`). Este módulo:

  1. exporta el modelo nativo actual (`/api/model/export`, formato auto_ontology);
  2. añade, por cada puente curado vigente en la versión, una FK semántica desde la columna que
     referencia hacia el atributo de la columna clave (y crea ese atributo si el término no lo tiene);
  3. lo importa con `replace=false`: solo añade, nunca borra ni pisa lo que hay;
  4. guarda el modelo de antes y el importado, y exporta el de después.

Deshacer: `--undo DIR` vuelve a importar el modelo de antes con `replace=true`, que deja la capa
semántica exactamente como estaba.
"""
import argparse
import copy
import json
import re
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
from adapter import at_version, latest_version, load_contract  # noqa: E402

DATABASE = "novaretail"


def index(doc):
    """{'schema.tabla.columna': columna} y {'schema.tabla': tabla} del documento nativo."""
    columns, tables = {}, {}
    for db in doc.get("data_layer", {}).get("databases", []):
        for schema in db.get("schemas", []):
            if schema.get("database_name") not in (DATABASE, "", None):
                continue
            for table in schema.get("tables", []):
                key = f"{schema['name']}.{table['name']}"
                tables[key] = table
                for col in table.get("columns", []):
                    columns[f"{key}.{col['name']}"] = col
    return columns, tables


def is_key(name, columns, tables, keys=None):
    """Clave única de una sola columna. Con `keys` (leídas de la base) manda la base; si no, el documento."""
    if keys is not None:
        return name in keys
    column, table = columns[name], tables[name.rsplit(".", 1)[0]]
    return bool(column.get("is_unique")) or table.get("pk", []) in ([column["id"]], [column.get("name")])


def orient(rel, columns, tables, keys=None):
    """(columna que referencia, columna clave) o None si ninguna de las dos es clave."""
    a, b = rel["from"], rel["to"]
    if is_key(b, columns, tables, keys):
        return a, b
    if is_key(a, columns, tables, keys):
        return b, a
    return None


def keys_from_db(conn):
    """'schema.tabla.columna' con PK o UNIQUE de una sola columna, leídas de la fuente."""
    with conn.cursor() as cur:
        cur.execute("""SELECT n.nspname || '.' || c.relname || '.' || a.attname
                       FROM pg_constraint k JOIN pg_class c ON c.oid = k.conrelid
                       JOIN pg_namespace n ON n.oid = c.relnamespace
                       JOIN pg_attribute a ON a.attrelid = k.conrelid AND a.attnum = k.conkey[1]
                       WHERE k.contype IN ('p', 'u') AND array_length(k.conkey, 1) = 1""")
        keys = {r[0] for r in cur.fetchall()}
    conn.rollback()
    return keys


def label(column_name):
    return " ".join(w.capitalize() for w in re.split(r"[_\W]+", column_name) if w)


def plan(doc, contract, version, keys=None):
    """Devuelve (documento con los puentes añadidos, informe). Función pura: no llama a NVIDIA."""
    doc = copy.deepcopy(doc)
    sem = doc.setdefault("semantic_layer", {})
    terms = sem.setdefault("terms", [])
    fks = sem.setdefault("semantic_fks", [])
    columns, tables = index(doc)
    report = []
    for status, rel in at_version(contract, version)["relationships"]:
        name = f"{rel['from']} → {rel['to']}"
        if status == "retired":
            report.append({"bridge": name, "action": "skip", "why": "retirado en esta versión (la importación no borra)"})
            continue
        missing = [c for c in (rel["from"], rel["to"]) if c not in columns]
        if missing:
            report.append({"bridge": name, "action": "error", "why": "NVIDIA no tiene la columna " + ", ".join(missing)})
            continue
        pair = orient(rel, columns, tables, keys)
        if not pair:
            report.append({"bridge": name, "action": "error", "why": "ninguna de las dos columnas es clave única"})
            continue
        source, target = pair
        target_table_id = tables[target.rsplit(".", 1)[0]]["id"]
        owners = [t for t in terms if target_table_id in t.get("represents", [])]
        if not owners:
            report.append({"bridge": name, "action": "error", "why": f"ningún término representa {target.rsplit('.', 1)[0]}"})
            continue
        attribute = next((a for t in owners for a in t.get("columns_attributes", [])
                          if a.get("column_id") == columns[target]["id"]), None)
        created_attribute = attribute is None
        if created_attribute:
            attribute = {"id": f"novaretail-bridge-{target}", "name": label(target.rsplit(".", 1)[1]),
                         "description": f"Key referenced across systems by {source} (curated bridge).",
                         "column_id": columns[target]["id"]}
            owners[0].setdefault("columns_attributes", []).append(attribute)
        source_id = columns[source]["id"]
        if any(f.get("column_id") == source_id and f.get("column_attribute_id") == attribute["id"] for f in fks):
            report.append({"bridge": name, "action": "exists", "why": f"{source} ya apunta a {target}"})
            continue
        fks.append({"column_attribute_id": attribute["id"], "column_id": source_id, "use_in_join_paths": True})
        report.append({"bridge": name, "action": "add", "fk": f"{source} → {target}",
                       "term": owners[0]["name"], "new_attribute": created_attribute})
    return doc, report


# --- NVIDIA ---------------------------------------------------------------------------
def export_native(client):
    r = client.api("POST", "/api/model/export", json={"databases": [], "format": "auto_ontology"}, timeout=300)
    return r.text


def import_native(client, text, replace):
    r = client.api("POST", "/api/model/import", params={"replace": str(replace).lower(), "embed": "true"},
                   files={"file": ("model.yaml", text.encode(), "application/x-yaml")}, timeout=900)
    return r.json()


def run(client, version, execute, directory):
    before_text = export_native(client)
    try:
        from case import connect
        with connect() as conn:
            keys = keys_from_db(conn)
    except Exception:  # noqa: BLE001 - sin acceso a la fuente, se usan las marcas del documento
        keys = None
    doc, report = plan(yaml.safe_load(before_text), load_contract(), version, keys)
    result = {"version": version, "bridges": report}
    if not execute or not any(r["action"] == "add" for r in report):
        return result
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    (directory / "before.yaml").write_text(before_text)
    payload = yaml.safe_dump(doc, sort_keys=False, allow_unicode=True)
    (directory / "imported.yaml").write_text(payload)
    result["import"] = import_native(client, payload, replace=False)
    (directory / "after.yaml").write_text(export_native(client))
    (directory / "manifest.json").write_text(json.dumps(result, indent=2, ensure_ascii=False))
    result["backup"] = str(directory)
    return result


def undo(client, directory):
    before = (Path(directory) / "before.yaml").read_text()
    return import_native(client, before, replace=True)


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", default=None)
    p.add_argument("--apply", action="store_true", help="importa en NVIDIA; sin esta opción solo muestra el plan")
    p.add_argument("--undo", metavar="DIR", help="restaura el modelo guardado en DIR/before.yaml")
    a = p.parse_args()
    from lab_client import Client
    c = Client()
    c.login()
    if a.undo:
        print(json.dumps(undo(c, a.undo), indent=2, ensure_ascii=False))
        return
    version = a.version or latest_version(load_contract())
    out = ROOT / "lab/knowledge" / f"{time.strftime('%Y%m%d-%H%M%S')}-bridges-v{version}"
    print(json.dumps(run(c, version, a.apply, out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
