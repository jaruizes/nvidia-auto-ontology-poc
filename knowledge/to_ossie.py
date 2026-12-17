"""Publica una versión del contrato curado como modelo semántico Apache Ossie (0.3.0.dev0).

El contrato en Git es la fuente de verdad (contenido + gobierno). Ossie es el artefacto portable
que se publica a partir de él, igual que dbt genera Ossie para Snowflake.

  - Un dataset por tabla curada o referenciada por una relación, con sus columnas, clave primaria
    y descripción. La descripción del concepto va en `description`; su nombre de negocio en
    `ai_context.synonyms`.
  - Relaciones: las FK de la base de datos entre datasets publicados + los puentes curados del
    contrato (identidades, SKU), que no existen como FK.
  - Métricas: agregados portables por dataset (y AGG() a nivel de modelo) cuando se puede;
    si la métrica necesita joins, un dataset definido por consulta con un agregado encima.
  - El gobierno (versión, estado, deprecación) va en `nonportable_extensions` con
    vendor_name NOVARETAIL_GOVERNANCE: Ossie lo transporta pero no lo interpreta.

Las columnas se leen de la base de datos (introspección), así que la versión del contrato debe
corresponder al estado del esquema.
"""
import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "knowledge"), str(ROOT / "scripts")]
from adapter import at_version, latest_version, load_contract  # noqa: E402

OSSIE_VERSION = "0.3.0.dev0"
DATABASE = "novaretail"
GOVERNANCE = "NOVARETAIL_GOVERNANCE"
PG_TYPES = {
    "text": "String", "character varying": "String", "integer": "Integer", "bigint": "Integer",
    "smallint": "Integer", "numeric": "Decimal", "date": "Date", "boolean": "Boolean",
    "timestamp without time zone": "DateTime", "timestamp with time zone": "DateTimeTz",
}
OID_TYPES = {25: "String", 1043: "String", 23: "Integer", 20: "Integer", 21: "Integer",
             1700: "Decimal", 1082: "Date", 16: "Boolean"}


def dataset_name(table):
    return table.replace(".", "_")


def introspect(conn, tables):
    """{tabla: {columns: [(nombre, tipo)], pk: [...], unique: [[...]], fks: [(cols, tabla_ref, cols_ref)]}}"""
    meta = {t: {"columns": [], "pk": [], "fks": [], "unique": []} for t in tables}
    with conn.cursor() as cur:
        cur.execute("""SELECT table_schema || '.' || table_name, column_name, data_type FROM information_schema.columns
                       WHERE table_schema || '.' || table_name = ANY(%s) ORDER BY ordinal_position""", (list(tables),))
        for table, column, dtype in cur.fetchall():
            meta[table]["columns"].append((column, PG_TYPES.get(dtype, "Opaque")))
        cur.execute("""
          SELECT con.conrelid::regclass::text, con.contype,
                 array(SELECT a.attname FROM unnest(con.conkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = k.n ORDER BY k.i),
                 con.confrelid::regclass::text,
                 array(SELECT a.attname FROM unnest(con.confkey) WITH ORDINALITY k(n, i) JOIN pg_attribute a ON a.attrelid = con.confrelid AND a.attnum = k.n ORDER BY k.i)
          FROM pg_constraint con WHERE con.contype IN ('p', 'u', 'f') AND con.conrelid::regclass::text = ANY(%s)""", (list(tables),))
        for table, kind, cols, ref, ref_cols in cur.fetchall():
            if kind == "p":
                meta[table]["pk"] = list(cols)
                meta[table]["unique"].append(list(cols))
            elif kind == "u":
                meta[table]["unique"].append(list(cols))
            elif ref in meta:
                meta[table]["fks"].append((list(cols), ref, list(ref_cols)))
    missing = [t for t, m in meta.items() if not m["columns"]]
    if missing:
        raise ValueError(f"Tablas inexistentes en la fuente para esta versión del contrato: {missing}")
    conn.rollback()
    return meta


def query_columns(conn, sql):
    with conn.cursor() as cur:
        cur.execute(f"SELECT * FROM ({sql}) q LIMIT 0")
        cols = [(d.name, OID_TYPES.get(d.type_code, "Opaque")) for d in cur.description]
    conn.rollback()
    return cols


def governance(version, status, owner, **extra):
    data = {"contract_version": version, "status": status, "owner": owner}
    data.update({k: v for k, v in extra.items() if v})
    return [{"vendor_name": GOVERNANCE, "data": data}]


def field(name, datatype, description=None):
    f = {"name": name, "expression": {"sql": name}, "datatype": datatype}
    if description:
        f["description"] = description
    return f


def build(contract, version, conn):
    view = at_version(contract, version)
    owner = next(v["owner"] for v in contract["versions"] if v["version"] == version)
    concepts = {c["source"]: (s, c) for s, c in view["concepts"] if s != "retired"}
    relationships = [r for s, r in view["relationships"] if s != "retired"]
    metrics = [(s, m) for s, m in view["metrics"] if s != "retired"]
    attributes = {(a["source"], a["column"]): a for s, a in view["attributes"] if s != "retired"}

    tables = set(concepts) | {".".join(r[e].split(".")[:2]) for r in relationships for e in ("from", "to")}
    for _, m in metrics:
        tables |= set(m["ossie"].get("datasets", {}))
    meta = introspect(conn, tables)

    datasets = {}
    for table in sorted(tables):
        ds = {"name": dataset_name(table), "source": f"{DATABASE}.{table}"}
        if meta[table]["pk"]:
            ds["primary_key"] = meta[table]["pk"]
        uniques = [u for u in meta[table]["unique"] if u != meta[table]["pk"]]
        if uniques:
            ds["unique_keys"] = uniques
        if table in concepts:
            status, concept = concepts[table]
            ds["description"] = concept["description"]
            ds["ai_context"] = {"synonyms": [concept["name"]]}
            ds["nonportable_extensions"] = governance(version, status, owner, since=concept["since"])
        ds["fields"] = [field(col, dtype, (attributes.get((table, col)) or {}).get("description"))
                        for col, dtype in meta[table]["columns"]]
        datasets[table] = ds

    rels, seen = [], set()

    def add_rel(src, cols, dst, dst_cols, curated=False):
        key = (src, tuple(cols), dst, tuple(dst_cols))
        if key in seen:
            return
        seen.add(key)
        rel = {"name": f"{dataset_name(src)}__{'_'.join(cols)}__{dataset_name(dst)}", "from": dataset_name(src),
               "to": dataset_name(dst), "from_columns": cols, "to_columns": dst_cols}
        if curated:
            rel["ai_context"] = {"instructions": "Curated cross-system bridge; no foreign key exists in the source."}
        rels.append(rel)

    for table in sorted(tables):
        for cols, ref, ref_cols in meta[table]["fks"]:
            add_rel(table, cols, ref, ref_cols)
    for r in relationships:
        a, b = r["from"].rsplit(".", 1), r["to"].rsplit(".", 1)
        # Ossie lee las relaciones como ManyToOne desde `from`: `to` debe ser una clave.
        many, one = (b, a) if [a[1]] in meta[a[0]]["unique"] else (a, b)
        add_rel(many[0], [many[1]], one[0], [one[1]], curated=True)

    model_metrics = []
    for status, m in metrics:
        spec = m["ossie"]
        gov = governance(version, status, owner, since=m["since"], deprecated_in=m.get("deprecated_in"),
                         retired_in=m.get("retired_in"), replaced_by=m.get("replaced_by"))
        description = m["description"] if status == "active" else f"DEPRECATED in {m['deprecated_in']}. {m['description']}"
        if spec.get("query_dataset"):
            name = "m_" + m["id"]
            datasets[name] = {"name": name, "source": m["sql"], "description": f"Row-level basis of the metric '{m['name']}'.",
                              "fields": [field(c, t) for c, t in query_columns(conn, m["sql"])],
                              "metrics": [{"name": m["id"], "display_name": m["name"], "expression": {"sql": spec["aggregate"]},
                                           "description": description, "ai_context": {"synonyms": [m["name"]]},
                                           "nonportable_extensions": gov}]}
            continue
        for table, dataset_metrics in spec["datasets"].items():
            for name, expression in dataset_metrics.items():
                entry = {"name": name, "expression": {"sql": expression}}
                if "model" not in spec:
                    entry.update(display_name=m["name"], description=description, ai_context={"synonyms": [m["name"]]},
                                 nonportable_extensions=gov)
                datasets[table].setdefault("metrics", []).append(entry)
        if "model" in spec:
            model_metrics.append({"name": m["id"], "display_name": m["name"], "expression": {"sql": spec["model"]},
                                  "description": description, "ai_context": {"synonyms": [m["name"]]},
                                  "nonportable_extensions": gov})

    doc = {"version": OSSIE_VERSION, "name": f"novaretail_v{version.replace('.', '_')}",
           "description": "NovaRetail curated semantic model, published from the governed knowledge contract.",
           "ai_context": {"instructions": "Amounts in orders and tickets include VAT; invoices and credit notes exclude it. "
                                          "Reporting date is 2026-12-31."},
           "datasets": list(datasets.values()), "relationships": rels}
    if model_metrics:
        doc["metrics"] = model_metrics
    doc["nonportable_extensions"] = governance(version, "published", owner)
    return doc


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", default=None)
    p.add_argument("-o", "--output", type=Path, required=True)
    a = p.parse_args()
    from case import connect

    contract = load_contract()
    version = a.version or latest_version(contract)
    with connect() as conn:
        doc = build(contract, version, conn)
    a.output.parent.mkdir(parents=True, exist_ok=True)
    a.output.write_text(yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=120))
    print(f"{a.output}: {len(doc['datasets'])} datasets, {len(doc['relationships'])} relaciones, "
          f"{sum(len(d.get('metrics', [])) for d in doc['datasets']) + len(doc.get('metrics', []))} métricas")


if __name__ == "__main__":
    main()
