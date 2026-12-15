"""Explica una consulta del agente en términos de la ontología publicada.

El agente de NVIDIA devuelve la respuesta, el SQL y un resumen de lo que hizo (`thoughts`: qué
buscó en el catálogo semántico) y qué métricas certificadas se le mostraron y si las usó
(`custom_analyses_used`). No devuelve qué conceptos ni qué relaciones sostienen cada parte del SQL.

Este módulo lo reconstruye de forma determinista a partir del SQL y de la versión publicada:

  - cada tabla del SQL, con el concepto de negocio que la representa;
  - cada join, clasificado como relación curada de la ontología, FK física de la base de datos o
    ninguna de las dos (el agente lo ha deducido por su cuenta y conviene revisarlo);
  - las métricas certificadas que el agente vio y en qué grado las usó;
  - los pasos del agente, traducidos.

No llama a NVIDIA ni a la base de datos: recibe todo como argumentos para poder probarlo.
"""
import sqlglot
from sqlglot import exp

STAGES = {
    "executed": "Ejecutada tal cual",
    "reference": "Usada como referencia (mismas tablas y filtros)",
    "retrieved": "Consultada, pero no usada",
}

THOUGHT_PREFIXES = [
    ("Searching the data and writing SQL: ", ""),
    ("Looking up the catalog: ", "Consulta el catálogo semántico: "),
    ("Searching for: ", "Busca en la ontología: "),
    ("Looking through past conversations: ", "Revisa conversaciones anteriores: "),
    ("Running a query to check the data.", "Lanza una consulta de prueba para comprobar los datos."),
    ("Submitting the final query.", "Envía la consulta final."),
    ("Answering from what is recorded, without a query.", "Responde con lo registrado, sin consulta."),
]


def translate_thought(line):
    line = line.strip().lstrip("-").strip()
    for _ in range(2):  # «Etapa: Busca…» lleva dos prefijos
        for en, es in THOUGHT_PREFIXES:
            if line.startswith(en):
                line = es + line[len(en):]
    return line


def relation_key(a, b):
    return frozenset((a.lower(), b.lower()))


def explain(sql, published, physical_fks=(), answer=None, dialect="postgres"):
    """`published`: documento de la versión en vigor (registro). `physical_fks`: pares (col, col)."""
    answer = answer or {}
    out = {"version": published.get("version"), "concepts": [], "joins": [], "metrics": [], "steps": []}
    by_table = {c["source"].lower(): name for name, c in (published.get("concepts") or {}).items()}
    curated = {relation_key(r["from"], r["to"]) for r in published.get("relationships") or []}
    physical = {relation_key(a, b) for a, b in physical_fks}

    tree = None
    if sql.strip():
        try:
            tree = sqlglot.parse_one(sql, read=dialect)
        except sqlglot.errors.ParseError as e:
            out["error"] = f"No se ha podido analizar el SQL: {str(e).splitlines()[0]}"

    if tree is not None:
        # Una CTE que lee una sola tabla se trata como esa tabla, para seguir sus joins.
        ctes = {}
        for cte in tree.find_all(exp.CTE):
            sources = {f"{t.db}.{t.name}".lower() for t in cte.this.find_all(exp.Table) if t.db}
            ctes[cte.alias_or_name.lower()] = sources.pop() if len(sources) == 1 else None
        aliases, seen = {}, []
        for t in tree.find_all(exp.Table):
            if not t.db and t.name.lower() in ctes:
                if ctes[t.name.lower()]:
                    aliases[(t.alias_or_name or t.name).lower()] = ctes[t.name.lower()]
                continue
            full = f"{t.db}.{t.name}".lower() if t.db else t.name.lower()
            aliases[(t.alias_or_name or t.name).lower()] = full
            if full not in seen:
                seen.append(full)
        for full in seen:
            out["concepts"].append({"table": full, "concept": by_table.get(full)})

        done = set()
        for join in tree.find_all(exp.Join):
            on = join.args.get("on")
            pairs = []
            if on is not None:
                for eq in on.find_all(exp.EQ):
                    left, right = eq.left, eq.right
                    if isinstance(left, exp.Column) and isinstance(right, exp.Column):
                        pairs.append((left, right))
            for left, right in pairs:
                a = column_ref(left, aliases)
                b = column_ref(right, aliases)
                if not a or not b or relation_key(a, b) in done:
                    continue
                done.add(relation_key(a, b))
                key = relation_key(a, b)
                kind = "curated" if key in curated else "physical" if key in physical else "inferred"
                out["joins"].append({"from": a, "to": b, "kind": kind,
                                     "from_concept": by_table.get(a.rsplit(".", 1)[0]),
                                     "to_concept": by_table.get(b.rsplit(".", 1)[0])})

    names = {m["id"]: name for name, m in (published.get("metrics") or {}).items()}
    for entry in answer.get("custom_analyses_used") or []:
        out["metrics"].append({"name": entry.get("name") or names.get(entry.get("id"), entry.get("id")),
                               "stage": entry.get("stage"), "label": STAGES.get(entry.get("stage"), entry.get("stage"))})
    out["steps"] = [translate_thought(line) for line in (answer.get("thoughts") or "").splitlines() if line.strip()]
    return out


def column_ref(col, aliases):
    """`alias.columna` → `schema.tabla.columna` usando los alias del FROM/JOIN."""
    table = (col.table or "").lower()
    full = aliases.get(table)
    if not full and len(aliases) == 1 and not table:
        full = next(iter(aliases.values()))
    return f"{full}.{col.name.lower()}" if full else None


FK_SQL = """SELECT kn.nspname || '.' || kc.relname || '.' || ka.attname,
                   fn.nspname || '.' || fc.relname || '.' || fa.attname
    FROM pg_constraint c
    JOIN pg_class kc ON kc.oid = c.conrelid JOIN pg_namespace kn ON kn.oid = kc.relnamespace
    JOIN pg_class fc ON fc.oid = c.confrelid JOIN pg_namespace fn ON fn.oid = fc.relnamespace
    JOIN LATERAL unnest(c.conkey, c.confkey) AS k(src, dst) ON true
    JOIN pg_attribute ka ON ka.attrelid = c.conrelid AND ka.attnum = k.src
    JOIN pg_attribute fa ON fa.attrelid = c.confrelid AND fa.attnum = k.dst
    WHERE c.contype = 'f'"""


def physical_fks(cur):
    cur.execute(FK_SQL)
    return [tuple(r) for r in cur.fetchall()]
