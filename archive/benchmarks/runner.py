"""Isolated benchmark. Reuses pinned deployment, never touches Business Lab."""
import argparse, hashlib, json, os, re, secrets, sys, time
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments"))
from run import Lab, MODELS, PIN, UP, command, parse_sse, wait_for
from context import build
from agent import ReferenceAgent
from evaluation import evaluate
from dashboard_report import report
import sqlglot
from sqlglot import exp
import yaml
STRATEGIES=("raw","documented","semantic-layer","ossie","ontology","enriched")
RESULTS=ROOT/"benchmarks/results"
CASES=json.loads((ROOT/"benchmarks/cases.json").read_text())
def save(path,data):
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data,indent=2,default=str)+"\n")
    tmp.replace(path)
def validate_sql(sql):
    if not isinstance(sql,str) or len(sql)>30000: raise ValueError("Invalid SQL")
    statements=sqlglot.parse(sql,read="postgres")
    if len(statements)!=1 or not isinstance(statements[0],exp.Query): raise ValueError("Only one read query allowed")
    tree=statements[0]
    forbidden={"Insert","Update","Delete","Merge","Create","Drop","Alter","Command","Copy","Into","Lock","Transaction","Commit","Rollback"}
    if any(type(n).__name__ in forbidden for n in tree.walk()): raise ValueError("Non-read SQL")
    if any(isinstance(n,exp.Anonymous) for n in tree.walk()): raise ValueError("Unapproved function")
    if any(isinstance(n,exp.Table) and (n.catalog or n.db not in ("","crm","ecommerce","pos","finance","inventory","marketing","benchmark_semantic")) for n in tree.walk()): raise ValueError("Unapproved schema")
    return tree.sql(dialect="postgres")
def reader_sql(lab,sql):
    sql=validate_sql(sql)
    # No psql meta commands: SQL is passed as one -c argument, not stdin.
    # Actual role restrictions + read-only transaction and timeout are independent defenses.
    wrapped="BEGIN READ ONLY; SET LOCAL statement_timeout='15s'; SELECT row_to_json(q) FROM ("+sql+") q LIMIT 1001; COMMIT;"
    raw=lab.compose(True,"exec","-T","-e","PGPASSWORD="+lab.reader,"postgres","psql","-X","-qAt","-h","127.0.0.1","-U","ontology_reader","-d","novaretail","-v","ON_ERROR_STOP=1","-c",wrapped,capture=True)
    rows=[json.loads(line) for line in raw.splitlines() if line.strip()]
    if len(rows)>1000: raise ValueError("Result exceeds row limit")
    return rows
def native(lab,question):
    with lab.api("POST","/api/chat/completions",json={"question":question,"target_db":"novaretail"},stream=True,timeout=900) as r:
        r.encoding="utf-8"
        return parse_sse(r.iter_lines(decode_unicode=True))
def main():
    p=argparse.ArgumentParser()
    p.add_argument("--strategy",choices=STRATEGIES+("all",),default="all")
    p.add_argument("--model",choices=MODELS,default="light")
    p.add_argument("--creation",choices=MODELS,default="super")
    p.add_argument("--scale",type=int,choices=range(1,11),default=1)
    p.add_argument("--port",type=int,default=13001)
    p.add_argument("--timeout",type=int,default=7200)
    p.add_argument("--limit",type=int)
    p.add_argument("--split",choices=["all","development","holdout"],default="all")
    p.add_argument("--report-only",action="store_true")
    a=p.parse_args()
    RESULTS.mkdir(parents=True,exist_ok=True)
    if a.report_only: report(RESULTS);return
    if not re.fullmatch(r"nvapi-[A-Za-z0-9_-]+",os.getenv("NVIDIA_API_KEY","")): p.error("Export NVIDIA_API_KEY")
    if a.limit is not None and a.limit<1: p.error("limit must be positive")
    selected=[c for c in CASES if a.split=="all" or c["holdout"]==(a.split=="holdout")]
    if a.limit: selected=selected[:a.limit]
    strategies=list(STRATEGIES) if a.strategy=="all" else [a.strategy]
    # Native discovery must see only the original six schemas, never semantic views.
    strategies.sort(key=lambda s: ("ontology","raw","documented","ossie","enriched","semantic-layer").index(s))
    need_ontology=any(s in ("ontology","ossie","enriched") for s in strategies)
    if need_ontology:
        command("git","submodule","update","--init","--recursive")
        if command("git","-C",str(UP),"rev-parse","HEAD",capture=True).strip()!=PIN: raise RuntimeError("Unexpected NVIDIA revision")
    run="kv-"+secrets.token_hex(4)
    lab=Lab(run,a)
    # Lab keeps its local env paths. Move reporting directory only, never secrets.
    out=RESULTS/run;out.mkdir()
    manifest={"run":run,"model":MODELS[a.model],"creation":MODELS[a.creation],"scale":a.scale,"strategies":strategies,"split":a.split,"case_ids":[c["id"] for c in selected],"cases_sha256":hashlib.sha256((ROOT/"benchmarks/cases.json").read_bytes()).hexdigest(),"status":"running","upstream":PIN}
    save(out/"manifest.json",manifest)
    rows=[]
    try:
        lab.set_models(MODELS[a.creation],MODELS[a.model])
        command("docker","network","create",lab.network)
        lab.compose(True,"up","-d","--wait","postgres")
        lab.compose(True,"run","--rm","seed")
        expected={c["id"]:lab.gold(c["sql"]) for c in selected if "sql" in c}
        if need_ontology:
            lab.compose(False,"up","-d","--build")
            lab.login();lab.compile("create")
            (out/"ontology.zip").write_bytes((lab.directory/"create.zip").read_bytes())
        ref=ReferenceAgent(lab.key,MODELS[a.model])
        for strategy in strategies:
            if strategy=="semantic-layer":
                # All native/Ossie queries have finished; prevent subsequent ingestion.
                if need_ontology: lab.compose(False,"stop","ingestion-service","auto-ontology")
                lab.compose(True,"exec","-T","postgres","psql","-X","-v","ON_ERROR_STOP=1","-U","novaretail","-d","novaretail","--single-transaction",stdin=(ROOT/"benchmarks/semantic_layer/views.sql").read_text())
            if strategy=="enriched":
                sys.path.insert(0,str(ROOT/"enrichment"))
                from adapter import apply
                apply(lab,True,out/"enrichment")
            context=None if strategy in ("ontology","enriched") else build(strategy,out/"ontology.zip")
            for c in selected:
                row={"id":c["id"],"category":c["category"],"question":c["question"],"holdout":c["holdout"],"strategy":strategy,"expected":expected.get(c["id"]),"usage":None}
                start=time.monotonic()
                try:
                    if strategy in ("ontology","enriched"):
                        answer=native(lab,c["question"])
                    else:
                        plan,usage=ref.ask(c["question"],context)
                        row["usage"]=usage
                        answer={"response":plan.get("response"),"decision":plan["decision"],"sql_code":plan.get("sql")}
                        if plan["decision"]=="query":
                            answer["sql_response_from_db"]=reader_sql(lab,plan["sql"])
                    row["answer"]=answer
                    row.update(evaluate(c,answer,row["expected"]))
                except Exception as exc:
                    row.update(status="technical_error",error=type(exc).__name__)
                row["seconds"]=time.monotonic()-start
                rows.append(row);save(out/"results.json",rows)
                print(strategy,c["id"],row["status"],flush=True)
        manifest["status"]="completed"
        if need_ontology: lab.cleanup()
        else:
            lab.compose(True,"down")
            command("docker","network","rm",lab.network)
    except Exception:
        manifest["status"]="failed"
        print("Failed; retained isolated resources:",run,flush=True)
        raise
    finally:
        save(out/"manifest.json",manifest)
        report(RESULTS)
if __name__=="__main__": main()
