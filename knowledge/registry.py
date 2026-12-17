"""Registro de publicación: qué versión de la ontología está en vigor para las aplicaciones.

El contrato en Git guarda todas las versiones. Publicar es otra cosa: una versión solo se publica
cuando se ha verificado contra el esquema actual de la fuente. Las aplicaciones de negocio leen
siempre `latest.json` y nunca el contrato ni las tablas físicas.

  lab/registry/latest.json      versión en vigor (instantánea resuelta de métricas y conceptos)
  lab/registry/v<x.y.z>.json    instantánea de cada versión publicada
  lab/registry/events.jsonl     bitácora del pipeline de cambio, para la demo

Con NVIDIA arrancado, el pipeline también aplica y certifica la versión en NVIDIA: el registro local
es la vista sin conexión de lo mismo.
"""
import json
import os
import time
from pathlib import Path

from adapter import at_version, load_contract

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = Path(os.getenv("NOVARETAIL_REGISTRY", ROOT / "lab/registry"))


def snapshot(contract, version):
    """Lo que ve un consumidor en esa versión: métricas activas y deprecadas, conceptos y relaciones."""
    view = at_version(contract, version)
    owner = next(v for v in contract["versions"] if v["version"] == version)
    return {
        "version": version,
        "change": owner["change"],
        "owner": owner["owner"],
        "metrics": {m["name"]: {"id": m["id"], "status": s, "sql": m["sql"], "description": m["description"],
                                "replaced_by": m.get("replaced_by")}
                    for s, m in view["metrics"] if s != "retired"},
        "concepts": {c["name"]: {"source": c["source"], "status": s} for s, c in view["concepts"] if s != "retired"},
        "relationships": [{"from": r["from"], "to": r["to"]} for s, r in view["relationships"] if s != "retired"],
    }


def event(step, status, detail="", directory=None, **extra):
    directory = Path(directory or REGISTRY)
    directory.mkdir(parents=True, exist_ok=True)
    entry = {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "step": step, "status": status, "detail": detail, **extra}
    with open(directory / "events.jsonl", "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def events(directory=None, limit=40):
    path = Path(directory or REGISTRY) / "events.jsonl"
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text().splitlines()[-limit:] if line.strip()]


def publish(version, schema, checks, contract=None, directory=None):
    """Escribe la instantánea y la marca como vigente. `schema` es la huella del esquema verificado."""
    directory = Path(directory or REGISTRY)
    directory.mkdir(parents=True, exist_ok=True)
    doc = snapshot(contract or load_contract(), version)
    doc.update(published_at=time.strftime("%Y-%m-%dT%H:%M:%S"), schema=schema, checks=checks)
    previous = latest(directory)
    doc["previous"] = previous["version"] if previous else None
    (directory / f"v{version}.json").write_text(json.dumps(doc, indent=2, ensure_ascii=False))
    tmp = directory / "latest.json.tmp"
    tmp.write_text(json.dumps(doc, indent=2, ensure_ascii=False))
    tmp.replace(directory / "latest.json")  # cambio atómico: un lector nunca ve un fichero a medias
    return doc


def latest(directory=None):
    path = Path(directory or REGISTRY) / "latest.json"
    return json.loads(path.read_text()) if path.exists() else None


def reset(directory=None):
    directory = Path(directory or REGISTRY)
    for p in directory.glob("*"):
        p.unlink()
