"""make knowledge-plan / knowledge-apply / knowledge-certify."""
import argparse
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from adapter import apply, latest_version, load_contract  # noqa: E402
from lab_client import Client  # noqa: E402


def main():
    p = argparse.ArgumentParser(description="Aplica una versión del contrato curado a NVIDIA Auto-Ontology")
    p.add_argument("--version", default=None, help="versión del contrato (por defecto, la última)")
    p.add_argument("--apply", action="store_true", help="escribe en NVIDIA; sin esta opción solo muestra el plan")
    p.add_argument("--certify", action="store_true", help="marca como certificado lo activo (decisión humana tras revisar)")
    a = p.parse_args()
    version = a.version or latest_version(load_contract())
    c = Client()
    c.login()
    out = ROOT / "lab/knowledge" / f"{time.strftime('%Y%m%d-%H%M%S')}-v{version}"
    print(json.dumps(apply(c, version, a.certify, a.apply, out), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
