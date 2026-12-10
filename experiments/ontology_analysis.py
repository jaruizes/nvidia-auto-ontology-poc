"""Compare Ossie physical mappings, not generated labels or UUIDs."""
import argparse, json, zipfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
REF=ROOT/"knowledge/reference"
def read_yaml(p): return yaml.safe_load(p.read_text())
def edge(a,b):
    # Preserve composite column pairing while ignoring traversal direction/order.
    def parse(x):
        t,c=x.rsplit(".",1); return t,c.split(",")
    ta,ca=parse(a);tb,cb=parse(b)
    if len(ca)!=len(cb) or not all(ca+cb): raise ValueError("unpaired columns")
    pairs=sorted(zip(ca,cb))
    if ta>tb: return edge(b,a)
    if ta==tb: pairs=min(pairs,sorted((y,x) for x,y in pairs))
    return (ta+"."+",".join(x for x,y in pairs),tb+"."+",".join(y for x,y in pairs))
def inspect(path):
    with zipfile.ZipFile(path) as z:
        def load(name):
            matches=[n for n in z.namelist() if Path(n).name==name]
            if len(matches)!=1: raise ValueError("missing or duplicate "+name)
            return yaml.safe_load(z.read(matches[0]))
        s=load("semantic_model.yaml"); o=load("ontology.yaml"); m=load("mapping.yaml")
    datasets={}; fields={}; unresolved=[]
    for d in s["datasets"]:
        src=".".join(d["source"].split(".")[-2:]); aliases={}
        for f in d.get("fields",[]):
            expr=f.get("expression",{}).get("dialects",[])
            physical=next((x["expression"] for x in expr if x.get("dialect")=="ANSI_SQL"),None)
            if physical and physical.isidentifier():
                aliases[f["name"]]=physical
                fields[src+"."+physical]={"name":f["name"],"description":f.get("description"),"datatype":f.get("datatype")}
        datasets[d["name"]]=(src,aliases)
    edges=set()
    for r in s.get("relationships",[]):
        try:
            a,af=datasets[r["from"]]; b,bf=datasets[r["to"]]
            def cols(xs,fs):
                if not xs: raise ValueError("empty columns")
                return ",".join(fs.get(x,x) for x in xs)
            edges.add(edge(a+"."+cols(r["from_columns"],af),b+"."+cols(r["to_columns"],bf)))
        except (KeyError,ValueError,TypeError):
            unresolved.append(r.get("name","unknown"))
    return {"sources":sorted({v[0] for v in datasets.values()}),"edges":sorted(edges),"fields":fields,"concept_count":len(o.get("ontology",[])),"mapping_count":len(m.get("concept_mappings",[])),"unresolved":unresolved}
def evaluate(model,phase):
    ref=read_yaml(REF/"relationships.yaml")
    required={edge(r["from"],r["to"]) for r in ref["required"] if phase=="update" or r["phase"]=="create"}
    optional={edge(*r) for r in ref["accepted_optional"]}
    rejected={edge(*r) for r in ref["rejected"]}
    actual={tuple(x) for x in model["edges"]}
    tp=actual&required; missing=required-actual; wrong=actual&rejected
    accepted=actual&optional; unknown=actual-required-optional-rejected
    # Open-world reference: unknown edges are not automatically false.
    precision=(len(tp)+len(accepted))/(len(tp)+len(accepted)+len(wrong)) if tp or accepted or wrong else None
    recall=len(tp)/len(required) if required else None
    f1=2*precision*recall/(precision+recall) if precision is not None and recall is not None and precision+recall else 0
    expected={c["source"] for c in read_yaml(REF/"concepts.yaml") if phase=="update" or c["phase"]=="create"}
    sources=set(model["sources"])
    issues=[]
    for c in read_yaml(REF/"business-rules.yaml")["attribute_checks"]:
        key=c["source"]+"."+c["column"]; field=model["fields"].get(key)
        if field and field["name"]==c["forbidden_name"]: issues.append({"field":key,"actual":field["name"],"expected":c["expected"]})
    return {"precision_known":precision,"recall":recall,"f1_known":f1,"matched":sorted(tp),"missing":sorted(missing),"incorrect":sorted(wrong),"unclassified":sorted(unknown),"optional":sorted(accepted),"missing_sources":sorted(expected-sources),"attribute_issues":issues,"cross_domain":sum(a.split(".")[0]!=b.split(".")[0] for a,b in actual),"unresolved":model["unresolved"],"sources":model["sources"],"edges":model["edges"]}
def diff(a,b):
    ea={tuple(x) for x in a["edges"]};eb={tuple(x) for x in b["edges"]}
    fa=a["fields"];fb=b["fields"]
    return {"added_edges":sorted(eb-ea),"removed_edges":sorted(ea-eb),"added_sources":sorted(set(b["sources"])-set(a["sources"])),"removed_sources":sorted(set(a["sources"])-set(b["sources"])),"changed_fields":[{"field":k,"before":fa[k],"after":fb[k]} for k in sorted(fa.keys()&fb.keys()) if fa[k]!=fb[k]],"added_fields":sorted(fb.keys()-fa.keys()),"removed_fields":sorted(fa.keys()-fb.keys())}
def scan(root):
    for directory in sorted(Path(root).glob("mm-*")):
        models={}
        for phase in ("create","update"):
            p=directory/(phase+".zip")
            if p.exists():
                models[phase]=inspect(p)
                (directory/(phase+"-knowledge.json")).write_text(json.dumps(evaluate(models[phase],phase),indent=2))
        if len(models)==2:
            (directory/"semantic-diff.json").write_text(json.dumps(diff(models["create"],models["update"]),indent=2))
def main():
    p=argparse.ArgumentParser();p.add_argument("archives",nargs="*",type=Path);p.add_argument("--root",type=Path,default=ROOT/"experiments/runs");p.add_argument("--phase",choices=["create","update"],default="create");a=p.parse_args()
    if not a.archives: scan(a.root)
    elif len(a.archives)==1: print(json.dumps(evaluate(inspect(a.archives[0]),a.phase),indent=2))
    elif len(a.archives)==2: print(json.dumps(diff(*(inspect(x) for x in a.archives)),indent=2))
    else: p.error("provide at most two archives")
if __name__=="__main__": main()
