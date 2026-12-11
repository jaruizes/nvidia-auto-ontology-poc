"""Offline dashboard, only measured results; no external resources."""
import json
from pathlib import Path
def report(root):
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    runs=[]
    for p in sorted(root.glob("kv-*/manifest.json")):
        m=json.loads(p.read_text());f=p.parent/"results.json"
        runs.append({"manifest":m,"rows":json.loads(f.read_text()) if f.exists() else []})
    data=json.dumps(runs,ensure_ascii=True).replace("<","\\u003c")
    html=(Path(__file__).parent/"dashboard.html").read_text().replace("__DATA__",data)
    (root/"dashboard.html").write_text(html)
    print("Dashboard:",root/"dashboard.html")
