"""Cliente mínimo de la API pública de NVIDIA Auto-Ontology (v1.4.0) para el Business Lab.

Solo habla con un gateway en loopback, nunca imprime secretos y nunca ejecuta SQL del usuario.
"""
import argparse
import io
import json
import os
import time
import zipfile
from pathlib import Path
from urllib.parse import quote, urlparse

import requests

ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / "infrastructure/auto-ontology.env"
RETRYABLE = (429, 500, 502, 503, 504)


def read_env(path=ENV_FILE):
    result = {}
    for line in Path(path).read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            result[key.strip()] = value.strip().strip('"').strip("'")
    return result


def wait_for(fn, timeout, label, interval=3):
    """Repite fn hasta que devuelva algo verdadero; tolera errores transitorios del gateway."""
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            value = fn()
        except requests.RequestException as exc:
            status = getattr(exc.response, "status_code", None)
            if isinstance(exc, requests.HTTPError) and status not in RETRYABLE:
                raise
            value = None
        if value:
            return value
        time.sleep(interval)
    raise TimeoutError(label)


def parse_sse(lines):
    """Devuelve el evento `result` de /api/chat/completions o falla si el stream no termina."""
    answer, done = None, False
    for line in lines:
        if not line or not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        event = json.loads(data)
        if event.get("type") == "error":
            raise RuntimeError(event.get("message", "agent error"))
        if event.get("type") == "result":
            answer = event["answer"]
    if not done or answer is None:
        raise RuntimeError("Respuesta SSE incompleta")
    return answer


def summarize_zip(content):
    """Cuenta las colecciones de una exportación Ossie sin interpretar su anidamiento."""
    import yaml

    summary = {}
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        for name in ("semantic_model.yaml", "ontology.yaml", "mapping.yaml"):
            matches = [n for n in archive.namelist() if Path(n).name == name]
            if len(matches) != 1:
                raise ValueError("Falta o está duplicado " + name)
            doc = yaml.safe_load(archive.read(matches[0])) or {}
            summary[name] = {k: len(v) for k, v in doc.items() if isinstance(v, (list, dict))}
    return summary


class Client:
    def __init__(self, env=None):
        cfg = env if env is not None else read_env()
        self.base = cfg.get("APP_URL", "http://localhost:3000").rstrip("/")
        url = urlparse(self.base)
        # El login de administrador solo se envía al laboratorio local.
        if url.scheme not in ("http", "https") or url.hostname not in ("localhost", "127.0.0.1", "::1") or url.username or url.password:
            raise ValueError("APP_URL debe ser una URL de loopback")
        self.s = requests.Session()
        self.s.trust_env = False
        self.s.headers["Origin"] = self.base
        self.email = cfg["AUTO_ONTOLOGY_ADMIN_EMAIL"]
        self.password = cfg["AUTO_ONTOLOGY_ADMIN_PASSWORD"]

    def api(self, method, path, **kw):
        r = self.s.request(method, self.base + path, timeout=kw.pop("timeout", 30), allow_redirects=False, **kw)
        if not 200 <= r.status_code < 300:
            raise requests.HTTPError(f"HTTP {r.status_code} en {path}", response=r)
        return r

    def data(self, path):
        return self.api("GET", path).json()["data"]

    def login(self):
        def attempt():
            try:
                self.api("POST", "/api/auth/sign-in/email", json={"email": self.email, "password": self.password})
                return self.status()
            except requests.RequestException:
                return None
        wait_for(attempt, 300, "El gateway local de NVIDIA no responde")

    # --- Compilación -------------------------------------------------------
    def status(self):
        return self.api("GET", "/api/semantic-compilation/status").json()

    def set_compilation(self, enabled):
        self.api("PUT", "/api/configurations/semantic-compilation", json={"enabled": enabled})

    def compile(self, timeout):
        old = self.status()
        if not old.get("running"):
            self.set_compilation(True)

        def completed():
            s = self.status()
            if s.get("last_failure_at") and s["last_failure_at"] != old.get("last_failure_at") and not s.get("running"):
                raise RuntimeError("La compilación semántica ha fallado; revisa make lab-logs")
            fresh = s.get("last_success_at") and (s["last_success_at"] != old.get("last_success_at") or old.get("running"))
            if s.get("calculated") and not s.get("running") and fresh:
                return s
        return wait_for(completed, timeout, "No hay una compilación nueva con éxito")

    # --- Consulta ------------------------------------------------------------
    def ask(self, question, target_db="novaretail"):
        with self.api("POST", "/api/chat/completions", json={"question": question, "target_db": target_db}, stream=True, timeout=900) as r:
            r.encoding = "utf-8"
            return parse_sse(r.iter_lines(decode_unicode=True))

    def coverage(self, question):
        """Cobertura semántica de la pregunta (base de `check_answerable` en el MCP)."""
        return self.api("POST", "/api/question-entity-coverage", json={"question": question}).json()["data"]

    # --- Exportación Ossie --------------------------------------------------
    def export_bytes(self):
        return self.api("POST", "/api/model/export", json={"databases": [], "format": "ossie", "include_ontology": True}, timeout=300).content

    def export(self, path):
        content = self.export_bytes()
        summary = summarize_zip(content)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            raise FileExistsError(path)
        path.write_bytes(content)
        path.chmod(0o600)
        return {"export": str(path), "summary": summary}

    # --- Etiquetas (convención de deprecación) -------------------------------
    def tag_id(self, name):
        tags = self.api("GET", "/api/tags").json()["data"]
        found = [t["id"] for t in tags if t.get("name") == name]
        if found:
            return found[0]
        return self.api("POST", "/api/tags", json={"name": name}).json()["data"]["id"]

    def tag(self, name, target_type, target_id):
        tid = quote(self.tag_id(name), safe="")
        self.api("POST", f"/api/tags/{tid}/targets", json={"type": target_type, "id": target_id})


def main():
    p = argparse.ArgumentParser(description="Business Lab: estado, compilación, preguntas y exportación")
    p.add_argument("action", choices=["status", "compile", "ask", "coverage", "export"])
    p.add_argument("--question", default=os.getenv("QUESTION", ""))
    p.add_argument("--output", type=Path)
    p.add_argument("--timeout", type=int, default=7200)
    a = p.parse_args()
    if a.action in ("ask", "coverage") and not a.question.strip():
        p.error("indica QUESTION o --question")
    c = Client()
    c.login()
    if a.action == "status":
        result = c.status()
    elif a.action == "compile":
        result = c.compile(a.timeout)
    elif a.action == "ask":
        result = c.ask(a.question)
    elif a.action == "coverage":
        result = c.coverage(a.question)
    else:
        result = c.export(a.output or ROOT / "lab/exports" / (time.strftime("%Y%m%d-%H%M%S") + ".zip"))
    print(json.dumps(result, indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
