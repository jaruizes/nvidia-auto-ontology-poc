"""Native API enrichment. No direct writes to the NVIDIA store."""
import json, hashlib, time
from pathlib import Path
from urllib.parse import quote
ROOT=Path(__file__).resolve().parents[1]
CURATED=ROOT/"knowledge/curated/novaretail.json"
def knowledge(): return json.loads(CURATED.read_text())
def data(client,path): return client.api("GET",path).json()["data"]
def resolve(client, sources):
    found={}
    page=client.api("GET","/api/terms").json()
    for term in page["terms"]:
        tid=quote(term["id"],safe="")
        details=data(client,f"/api/exploration/terms/{tid}/details")
        for table in details["tables"]:
            if table.get("database_name")!="novaretail" or "REPRESENTS" not in table.get("relationship_types",[]): continue
            key=f"{table['schema_name']}.{table['name']}"
            if key in sources:
                if key in found and found[key]!=tid: raise ValueError("Ambiguous term: "+key)
                found[key]=tid
    if sources-set(found): raise ValueError("Missing terms: "+str(sorted(sources-set(found))))
    return found
def plan(client):
    k=knowledge()
    ids=resolve(client,{x["source"] for kind in ("concepts","attributes","metrics") for x in k[kind]})
    operations=[]
    for c in k["concepts"]:
        tid=ids[c["source"]];path=f"/api/terms/{tid}"
        old=data(client,path); wanted={"description":c["description"],"description_certified":False}
        if old.get("description")!=wanted["description"]: operations.append(("PATCH",path,wanted))
    for a in k["attributes"]:
        tid=ids[a["source"]];path=f"/api/terms/{tid}/column-attributes"
        rows=data(client,path)
        matches=[r for r in rows if r.get("source_column")==a["column"] or (r.get("primary_column") or {}).get("name")==a["column"]]
        if len(matches)!=1: raise ValueError("Attribute not uniquely resolved: "+a["source"]+"."+a["column"])
        old=matches[0];wanted={"name":a["name"],"description":a["description"],"certified":False}
        if any(old.get(key)!=wanted[key] for key in ("name","description")): operations.append(("PATCH",path+"/"+quote(old["id"],safe=""),wanted))
    for m in k["metrics"]:
        tid=ids[m["source"]];path=f"/api/terms/{tid}/sql-attributes"
        rows=data(client,path); name="NovaRetail: "+m["name"]
        matches=[r for r in rows if r.get("name")==name]
        if len(matches)>1: raise ValueError("Duplicate managed metric "+name)
        wanted={"name":name,"description":m["description"],"expression":m["sql"],"term_id":tid,"source":"manual"}
        if matches:
            old=matches[0]
            if old.get("expression")!=m["sql"] or old.get("description")!=m["description"]:
                operations.append(("PUT","/api/sql-attributes/"+quote(old["id"],safe=""),wanted))
        else: operations.append(("POST","/api/sql-attributes",wanted))
    return operations
def apply(client, execute=False, directory=None):
    if client.api("GET","/api/semantic-compilation/status").json().get("running"): raise RuntimeError("Wait for compilation to finish")
    ops=plan(client)
    if not execute: return {"operations":ops,"relationships":"Documented in terms and SQL bridges; no native edge mutation API used"}
    directory=Path(directory);directory.mkdir(parents=True,exist_ok=False,mode=0o700)
    def export(name):
        r=client.api("POST","/api/model/export",json={"databases":[],"format":"ossie","include_ontology":True},timeout=300)
        p=directory/name;p.write_bytes(r.content);p.chmod(0o600)
    export("before.zip")
    # Freeze scheduled compilation; explicit re-enable via lab-compile.
    client.api("PUT","/api/configurations/semantic-compilation",json={"enabled":False})
    if client.api("GET","/api/semantic-compilation/status").json().get("running"): raise RuntimeError("Compilation still running")
    journal=[]
    for method,path,payload in ops:
        if "expression" in payload:
            client.api("POST","/api/sql-attributes/validate",json={"expression":payload["expression"],"term_id":payload["term_id"]})
        client.api(method,path,json=payload)
        journal.append({"method":method,"path":path})
        (directory/"journal.json").write_text(json.dumps(journal,indent=2))
    export("after.zip")
    result={"applied":len(journal),"curated_sha256":hashlib.sha256(CURATED.read_bytes()).hexdigest(),"status":"applied_not_certified","native_edges_created":0}
    (directory/"manifest.json").write_text(json.dumps(result,indent=2))
    return result
