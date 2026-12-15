"""Copiloto de campañas: una aplicación de negocio que solo habla en términos de la ontología.

La operación está en playbook.yaml (métricas por su nombre de negocio). En cada petición la
aplicación pregunta a la capa de conocimiento por la versión en vigor y resuelve el SQL de cada
métrica. Si el modelo SQL cambia y se publica una versión nueva, la aplicación la usa sin cambiar
una línea.

Para comparar, la misma operación con el SQL escrito a mano dentro de la aplicación (como se hace
sin ontología). Ese lado se rompe con el cambio de esquema.

Fuente del conocimiento (KNOWLEDGE_SOURCE):
  registry  (por defecto) el registro de publicación local, lab/registry/latest.json
  nvidia    los atributos SQL certificados en NVIDIA Auto-Ontology (necesita el laboratorio arrancado)
"""
import os
import sys
import time
from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
import registry  # noqa: E402

PLAYBOOK = yaml.safe_load((HERE / "playbook.yaml").read_text())
SOURCE = os.getenv("KNOWLEDGE_SOURCE", "registry")


# --- Capa de conocimiento ------------------------------------------------------
class RegistryKnowledge:
    """Lee la versión publicada en cada petición: no hay caché que invalidar."""

    def current(self):
        doc = registry.latest()
        if not doc:
            raise HTTPException(503, "No hay ninguna versión publicada. Ejecuta: make app-publish VERSION=1.0.0")
        return {"source": "registro local", "version": doc["version"], "published_at": doc["published_at"],
                "change": doc["change"], "metrics": doc["metrics"]}


class NvidiaKnowledge:
    """Atributos SQL gestionados y certificados en NVIDIA. No verificado sin clave de NVIDIA."""

    def __init__(self):
        from lab_client import Client
        self.client = Client()
        self.client.login()
        self.cache = (0, None)

    def current(self):
        from urllib.parse import quote

        from adapter import managed_base
        if time.time() - self.cache[0] < 15:
            return self.cache[1]
        metrics = {}
        for term in self.client.api("GET", "/api/terms").json()["terms"]:
            for attr in self.client.data(f"/api/terms/{quote(term['id'], safe='')}/sql-attributes"):
                name = managed_base(attr.get("name"))
                if name and attr.get("certified"):
                    metrics[name] = {"sql": attr["expression"], "status": "active", "description": attr.get("description")}
        doc = registry.latest() or {}
        out = {"source": "NVIDIA Auto-Ontology", "version": doc.get("version", "?"), "published_at": doc.get("published_at"),
               "change": doc.get("change"), "metrics": metrics}
        self.cache = (time.time(), out)
        return out


_knowledge = None


def knowledge():
    global _knowledge
    if _knowledge is None:
        _knowledge = NvidiaKnowledge() if SOURCE == "nvidia" else RegistryKnowledge()
    return _knowledge


# --- Composición sobre la interfaz de las métricas --------------------------------
def compose(step, sql):
    """Consulta sobre la métrica tratada como caja negra: solo usa sus columnas de salida."""
    if step["compute"] == "count":
        return f"SELECT COUNT(*) AS value FROM ({sql}) m", None
    where = []
    if step.get("window"):
        where.append(f"m.{step['window']} > %(ref)s::date - %(days)s AND m.{step['window']} <= %(ref)s::date")
    if step.get("latest"):
        col = step["latest"]
        where.append(f"m.{col} = (SELECT MAX(l.{col}) FROM ({sql}) l WHERE l.{col} <= %(ref)s::date)")
    if step.get("only_candidates"):
        where.append(f"m.{step['by']} = ANY(%(candidates)s)")
    q = f"SELECT m.{step['by']} AS key, SUM(m.value) AS value FROM ({sql}) m"
    if where:
        q += " WHERE " + " AND ".join(where)
    q += f" GROUP BY m.{step['by']}"
    if step.get("top"):
        q += " ORDER BY value DESC, key LIMIT %(top)s"
    return q, step["by"]


def connect():
    from case import connect as reader
    return reader()


def run_steps(resolve):
    """Ejecuta la operación. `resolve(step)` devuelve (sql, metadatos) para cada paso."""
    p = PLAYBOOK["parameters"]
    params = {"ref": PLAYBOOK["reference_date"], "days": p["window_days"], "top": p["top"], "candidates": []}
    steps, values = [], {}
    with connect() as conn, conn.cursor() as cur:
        for s in PLAYBOOK["steps"]:
            entry = {"id": s["id"], "question": s["question"], "metric": s.get("metric")}
            start = time.perf_counter()
            try:
                sql, meta = resolve(s)
                entry.update(meta)
                entry["sql"] = sql
                cur.execute(sql, params)
                rows = cur.fetchall()
            except HTTPException:
                raise
            except Exception as e:  # noqa: BLE001 - se muestra el fallo tal cual en la pantalla
                conn.rollback()
                entry.update(ok=False, error=str(e).splitlines()[0], ms=round((time.perf_counter() - start) * 1000))
                steps.append(entry)
                return {"ok": False, "steps": steps, "failed_at": s["id"]}
            entry.update(ok=True, ms=round((time.perf_counter() - start) * 1000), rows=len(rows),
                         preview=[[str(v) for v in r] for r in rows[:5]])
            steps.append(entry)
            values[s["id"]] = rows[0][0] if s["compute"] == "count" else {k: v for k, v in rows}
            if s.get("top"):
                params["candidates"] = [k for k, _ in rows]
    proposal = []
    for sku, demand in values["demand"].items():
        stock = values["stock"].get(sku, 0)
        incoming = values["incoming"].get(sku, 0)
        need = int(demand) * p["uplift"] * p["months"]
        proposal.append({"sku": sku, "demand": int(demand), "need": need, "stock": int(stock), "incoming": int(incoming),
                         "order": max(0, need - int(stock) - int(incoming)), "ok": stock + incoming >= need})
    return {"ok": True, "steps": steps, "audience": values["audience"], "proposal": proposal}


# --- Lo mismo, con el SQL escrito a mano en la aplicación (sin ontología) ---------
LEGACY_SQL = {
    "audience": """SELECT COUNT(DISTINCT c.customer_id) FROM crm.customer_identities c
        LEFT JOIN ecommerce.orders o ON o.user_id = c.web_ref AND o.status = 'COMPLETED'
             AND o.delivered_at > %(ref)s::date - 90 AND o.delivered_at <= %(ref)s::date
        LEFT JOIN pos.tickets t ON t.card_ref = c.card_ref AND t.sold_at > %(ref)s::date - 90 AND t.sold_at <= %(ref)s::date
        WHERE o.order_id IS NOT NULL OR t.ticket_id IS NOT NULL""",
    "demand": """SELECT sku, SUM(units) FROM (
          SELECT p.sku, o.ordered_at AS d, i.qty AS units FROM ecommerce.order_items i
            JOIN ecommerce.orders o USING (order_id) JOIN ecommerce.products p USING (product_id) WHERE o.status = 'COMPLETED'
          UNION ALL
          SELECT a.sku, t.sold_at, l.units FROM pos.ticket_lines l JOIN pos.tickets t USING (ticket_id) JOIN pos.articles a USING (article_code)
        ) x WHERE d > %(ref)s::date - %(days)s AND d <= %(ref)s::date GROUP BY sku ORDER BY 2 DESC, sku LIMIT %(top)s""",
    "stock": """SELECT sku, SUM(on_hand - reserved) FROM inventory.stock_levels
        WHERE snapshot_at = (SELECT MAX(snapshot_at) FROM inventory.stock_levels WHERE snapshot_at <= %(ref)s::date)
          AND sku = ANY(%(candidates)s) GROUP BY sku""",
    "incoming": """SELECT sku, SUM(quantity) FROM inventory.purchase_orders WHERE status = 'OPEN'
        AND sku = ANY(%(candidates)s) GROUP BY sku""",
}


def run_with_ontology():
    k = knowledge().current()

    def resolve(step):
        m = k["metrics"].get(step["metric"])
        if not m:
            raise LookupError(f"La ontología {k['version']} no tiene la métrica '{step['metric']}'")
        sql, _ = compose(step, m["sql"])
        return sql, {"status": m.get("status"), "metric_sql": m["sql"]}

    out = run_steps(resolve)
    out["knowledge"] = {key: k[key] for key in ("source", "version", "published_at", "change")}
    return out


def run_hardcoded():
    return run_steps(lambda step: (LEGACY_SQL[step["id"]], {"metric": None}))


# --- API ---------------------------------------------------------------------------
app = FastAPI(title="Copiloto de campañas")


class Question(BaseModel):
    question: str


@app.get("/")
def index():
    return FileResponse(HERE / "index.html")


@app.get("/api/status")
def status():
    doc = registry.latest()
    return {"source": SOURCE, "playbook": {k: PLAYBOOK[k] for k in ("operation", "owner", "reference_date", "parameters")},
            "version": doc and {k: doc[k] for k in ("version", "published_at", "change", "previous")},
            "events": registry.events(limit=30)}


@app.post("/api/run")
def run():
    return {"ontology": run_with_ontology(), "hardcoded": run_hardcoded()}


@app.post("/api/ask")
def ask(q: Question):
    """Pregunta libre al agente de NVIDIA, que usa la misma ontología publicada."""
    try:
        from lab_client import Client
        c = Client()
        import requests
        requests.get(c.base, timeout=2)
        c.login()
    except Exception:  # noqa: BLE001
        raise HTTPException(503, "El agente necesita NVIDIA Auto-Ontology arrancado (make lab-start).") from None
    answer = c.ask(q.question)
    return {"response": answer.get("response"), "sql": answer.get("sql_code")}

