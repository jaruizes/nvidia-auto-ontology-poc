"""Generate offline HTML; no CDN or external calls."""
import json
from pathlib import Path
from scoring import score
def generate_dashboard(root):
    root=Path(root)
    cases={c["id"]:c for c in json.loads((Path(__file__).parent/"cases.json").read_text())}
    runs=[]
    for p in sorted(root.glob("*/manifest.json")):
        m=json.loads(p.read_text()); groups=[]; structure={}
        for f in sorted(p.parent.glob("*-results.json")):
            rows=[score(r,cases[r["id"]]) if r["id"] in cases else r for r in json.loads(f.read_text())]
            if rows: groups.append({"phase":f.name.split("-")[0],"model":rows[0]["query_model"],"rows":rows})
        for phase in ("create","update"):
            f=p.parent/(phase+"-structure.json")
            if f.exists(): structure[phase]=json.loads(f.read_text())
        runs.append({"name":p.parent.name,"creation":m["creation"],"update":m["update"],"groups":groups,"structure":structure})
    data=json.dumps(runs,ensure_ascii=True).replace("<","\\u003c")
    out=root/"dashboard.html"
    out.write_text((Path(__file__).parent/"dashboard.html").read_text().replace("__RUN_DATA__",data),encoding="utf-8")
    print("Dashboard:",out)
    return out
