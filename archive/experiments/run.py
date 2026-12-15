#!/usr/bin/env python3
"""Isolated sequential experiment runner for NVIDIA v1.3.0."""
import argparse
import csv
import hashlib
import io
import itertools
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time
import zipfile
from decimal import Decimal, InvalidOperation
import requests
import yaml
from scoring import scalar, equal_scalar, score
from dashboard import generate_dashboard
from ontology_analysis import scan

ROOT = Path(__file__).resolve().parents[1]
UP = ROOT / "infrastructure/auto-ontology"
PIN = "25318762ed36b717b4d87a6826e09ea42fccef3f"
LIGHT = "nvidia/nemotron-3.5-lightning-30b-a3b"
SUPER = "nvidia/nemotron-3.5-super-vl-120b-a12b"
MODELS = {"light": LIGHT, "super": SUPER}
CASES = json.loads((ROOT / "experiments/cases.json").read_text())
SERVICES = ["postgres","pgadmin","auto-ontology","ingestion-service","auto-ontology-migrate","frontend-migrate","auto-ontology-frontend"]

def command(*args, stdin=None, capture=False, env=None):
    return subprocess.run(args, cwd=ROOT, input=stdin, text=True, check=True,
                          stdout=subprocess.PIPE if capture else None, env=env).stdout

def save(path, data):
    path.write_text(json.dumps(data, indent=2, default=str) + "\n")

def wait_for(fn, timeout, label):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            value = fn()
        except requests.RequestException as exc:
            if isinstance(exc, requests.HTTPError) and exc.response is not None and exc.response.status_code not in (429, 500, 502, 503, 504):
                raise
            value = None
        if value:
            return value
        time.sleep(3)
    raise TimeoutError(label)

def parse_sse(lines):
    answer = None
    done = False
    for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            done = True
            break
        event = json.loads(data)
        if event["type"] == "error":
            raise RuntimeError(event.get("message", "agent error"))
        if event["type"] == "result":
            answer = event["answer"]
    if not done or answer is None:
        raise RuntimeError("Incomplete SSE response")
    return answer

def summarize_zip(content):
    with zipfile.ZipFile(io.BytesIO(content)) as z:
        def load(name):
            matches=[n for n in z.namelist() if Path(n).name==name]
            if len(matches)!=1:
                raise ValueError("Missing or duplicate "+name)
            return yaml.safe_load(z.read(matches[0]))
        semantic=load("semantic_model.yaml")
        ontology=load("ontology.yaml")
        mapping=load("mapping.yaml")
        # Preserve raw documents and report top-level collection counts without guessing nesting.
        return {name:{k:len(v) for k,v in doc.items() if isinstance(v,(list,dict))}
                for name,doc in [("semantic",semantic),("ontology",ontology),("mapping",mapping)]}

class Lab:
    def __init__(self, run, args):
        self.run=run
        self.args=args
        self.directory=ROOT/"experiments"/"runs"/run
        self.directory.mkdir(parents=True,exist_ok=False)
        self.network=run+"-net"
        self.owner=secrets.token_hex(16)
        self.reader=secrets.token_hex(16)
        self.admin=secrets.token_hex(16)
        self.dbpass=secrets.token_hex(16)
        self.secret=secrets.token_hex(32)
        self.key=os.environ["NVIDIA_API_KEY"]
        self.env=os.environ.copy()
        for k in list(self.env):
            if k.startswith(("POSTGRES_","READER_","DEFAULT_MODELS_","REASONING_","NON_REASONING_","EMBED_","RERANK_","AUTO_ONTOLOGY_")):
                self.env.pop(k)
        self.base=f"http://127.0.0.1:{args.port}"
        self.config=self.directory/"nvidia.env"
        self.sourceenv=self.directory/"source.env"
        self.sourceenv.write_text(f"POSTGRES_PASSWORD={self.owner}\nREADER_PASSWORD={self.reader}\nDATA_SCALE={args.scale}\n")
        self.sourceenv.chmod(0o600)
        # JSON is valid YAML and avoids interpolation in generated paths.
        self.sourceoverride=self.directory/"source.override.yaml"
        self.sourceoverride.write_text("services:\n  postgres:\n    ports: !reset []\nnetworks:\n  novaretail:\n    external: true\n    name: "+self.network+"\n")
        self.override=self.directory/"nvidia.override.yaml"
        # Replace fixed names, upstream env_file and public ports; unique DNS aliases.
        lines=["services:"]
        for s in SERVICES:
            lines += [f"  {s}:","    container_name: !reset null"]
            if s in ["postgres","pgadmin","auto-ontology","ingestion-service","auto-ontology-frontend"]:
                ports=f'["127.0.0.1:{args.port}:3000"]' if s=="auto-ontology-frontend" else "[]"
                lines += ["    ports: !override "+ports]
            if s not in ["postgres","pgadmin"]:
                lines += ["    env_file: !override ["+json.dumps(str(self.config))+"]",
                          "    environment:", "      POSTGRES_HOST: ontology-db"]
            if s=="postgres":
                lines += ["    networks:", "      default:", "        aliases: [ontology-db]"]
            if s in ["auto-ontology","ingestion-service"]:
                lines += ["    networks: [default, novaretail]"]
        lines += ["networks:","  novaretail:","    external: true","    name: "+self.network]
        self.override.write_text("\n".join(lines)+"\n")
        self.session=requests.Session()
        self.session.trust_env=False

    def compose(self, source, *args, **kw):
        base,override,envfile,project=(ROOT/"compose.yaml",self.sourceoverride,self.sourceenv,self.run+"-data") if source else (UP/"docker-compose.yml",self.override,self.config,self.run+"-ao")
        return command("docker","compose","-p",project,"--env-file",str(envfile),"-f",str(base),"-f",str(override),*args,env=self.env,**kw)

    def set_models(self, reasoning, query=None):
        # Backend and ingestion use the same env file; service-level override below
        # separates roles, so query model changes never alter ingestion model.
        vals={"POSTGRES_HOST":"ontology-db","POSTGRES_PORT":"5432","POSTGRES_USER":"postgres",
              "POSTGRES_DATABASE":"auto_ontology","POSTGRES_PASSWORD":self.dbpass,
              "PGADMIN_EMAIL":"admin@novaretail.example","PGADMIN_PASSWORD":self.admin,
              "APP_URL":self.base,"AUTO_ONTOLOGY_ADMIN_EMAIL":"admin@novaretail.example",
              "AUTO_ONTOLOGY_ADMIN_PASSWORD":self.admin,"AUTH_SECRET":self.secret,
              "DEFAULT_MODELS_API_KEY":self.key,"DEFAULT_MODELS_ENDPOINT":"https://integrate.api.nvidia.com/v1",
              "DEFAULT_MODELS_MODEL":LIGHT,"NON_REASONING_MODEL":LIGHT,
              "REASONING_MODEL":reasoning,"EMBED_MODEL":"nvidia/nemotron-3.5-embed-1b",
              "RERANK_MODEL":"nvidia/nemotron-3.5-rerank-8b",
              "RERANK_ENDPOINT":"https://ai.api.nvidia.com/v1/retrieval/nvidia/nemotron-3.5-rerank-8b/reranking",
              "CONNECTION_STRINGS":f"postgresql://ontology_reader:{self.reader}@novaretail-db:5432/novaretail",
              "INGEST_INTERVAL_HOURS":"24"}
        self.config.write_text("".join(f"{k}={v}\n" for k,v in vals.items()))
        self.config.chmod(0o600)
        # Override reasoning only on backend via generated YAML; keep same source and embeddings.
        txt=self.override.read_text()
        txt=re.sub(r"(?m)^      REASONING_MODEL:.*\n","",txt)
        marker="  auto-ontology:\n"
        start=txt.index(marker)
        end=txt.index("\n  ingestion-service:",start)
        section=txt[start:end].replace("      POSTGRES_HOST: ontology-db","      POSTGRES_HOST: ontology-db\n      REASONING_MODEL: "+(query or reasoning))
        self.override.write_text(txt[:start]+section+txt[end:])

    def api(self, method, path, **kwargs):
        r=self.session.request(method,self.base+path,timeout=kwargs.pop("timeout",30),**kwargs)
        r.raise_for_status()
        return r

    def login(self):
        def attempt():
            try:
                r=self.session.post(self.base+"/api/auth/sign-in/email",json={"email":"admin@novaretail.example","password":self.admin},headers={"Origin":self.base},timeout=10)
                if r.ok:
                    return self.api("GET","/api/configurations/semantic-compilation").json()
            except requests.RequestException:
                pass
            return None
        wait_for(attempt,300,"Gateway/admin login not ready")

    def mark(self, phase):
        save(self.directory/"state.json", {"phase":phase})
        print(f"[{self.run}] {phase}", flush=True)

    def ready(self):
        for service,url in [("auto-ontology","http://127.0.0.1:3001/api/health"),("ingestion-service","http://127.0.0.1:3002/health")]:
            try:
                self.compose(False,"exec","-T",service,"python","-c","import urllib.request; urllib.request.urlopen("+repr(url)+", timeout=5).read()",capture=True)
            except subprocess.CalledProcessError:
                return False
        return self.status()

    def wait_ready(self):
        return wait_for(self.ready,300,"Backend/ingestion readiness timeout")

    def status(self):
        return self.api("GET","/api/semantic-compilation/status").json()

    def compile(self, phase):
        self.mark("compiling_"+phase)
        before=self.wait_ready()
        old=before.get("last_success_at")
        old_failure=before.get("last_failure_at")
        started=time.monotonic()
        self.api("PUT","/api/configurations/semantic-compilation",json={"enabled":True})
        def completed():
            s=self.status()
            if s.get("last_failure_at") and s["last_failure_at"]!=old_failure and not s.get("running"):
                raise RuntimeError("Semantic compilation failed: "+str(s))
            if s.get("calculated") and not s.get("running") and s.get("last_success_at") and s["last_success_at"]!=old:
                return s
        status=wait_for(completed,self.args.timeout,"No fresh successful compilation")
        self.api("PUT","/api/configurations/semantic-compilation",json={"enabled":False})
        save(self.directory/(phase+"-compilation.json"),{"seconds":time.monotonic()-started,"status":status})
        r=self.api("POST","/api/model/export",json={"databases":[],"format":"ossie","include_ontology":True},timeout=300)
        structure=summarize_zip(r.content)
        expected=27 if phase=="create" else 28
        if structure["semantic"].get("datasets")!=expected or structure["ontology"].get("ontology")!=expected:
            raise RuntimeError(f"Unexpected {phase} snapshot coverage: {structure}")
        (self.directory/(phase+".zip")).write_bytes(r.content)
        save(self.directory/(phase+"-structure.json"),summarize_zip(r.content))

    def gold(self, sql):
        return self.compose(True,"exec","-T","postgres","psql","-X","-qAt","-v","ON_ERROR_STOP=1","-U","novaretail","-d","novaretail","-c","BEGIN READ ONLY; "+sql+"; COMMIT;",capture=True).strip()

    def evaluate(self, phase, query, ingestion):
        self.set_models(ingestion,query)
        self.compose(False,"up","-d","--no-deps","--force-recreate","auto-ontology")
        # Session persists in frontend DB, backend is recreated to reload reasoning.
        def ready():
            try:
                return self.status().get("calculated")
            except requests.RequestException:
                return False
        wait_for(ready,300,"Query backend not ready")
        self.mark("evaluating_"+phase)
        output=self.directory/(phase+"-"+hashlib.sha256(query.encode()).hexdigest()[:10]+"-results.json")
        rows=json.loads(output.read_text()) if output.exists() else []
        rows=[r for r in rows if r.get("status") not in ("error","technical_error")]
        done={(r["id"],r["repeat"]) for r in rows}
        for case in CASES:
            if case.get("phase")=="update" and phase!="update":
                continue
            for repetition in range(self.args.repeats):
                if (case["id"],repetition+1) in done: continue
                row={"id":case["id"],"question":case["question"],"repeat":repetition+1,"query_model":query}
                start=time.monotonic()
                try:
                    if "sql" in case:
                        row["expected"]=self.gold(case["sql"])
                    with self.api("POST","/api/chat/completions",json={"question":case["question"],"target_db":"novaretail"},stream=True,timeout=900) as r:
                        r.encoding="utf-8"
                        answer=parse_sse(r.iter_lines(decode_unicode=True))
                    row["answer"]=answer
                    row=score(row,case)
                except Exception as exc:
                    row.update(status="technical_error",error=type(exc).__name__)
                row["seconds"]=time.monotonic()-start
                rows.append(row)
                print(phase,query,case["id"],row["status"],flush=True)
                save(output,rows)

    def execute(self, create, update, queries, paired=False):
        save(self.directory/"manifest.json",{"upstream":PIN,"creation":create,"update":update,"queries":queries,"scale":self.args.scale,"repeats":self.args.repeats,
             "delta_sha256":hashlib.sha256((ROOT/"experiments/delta.sql").read_bytes()).hexdigest(),
             "cases_sha256":hashlib.sha256((ROOT/"experiments/cases.json").read_bytes()).hexdigest()})
        self.mark("provisioning")
        self.set_models(create)
        command("docker","network","create",self.network)
        self.compose(True,"config","--quiet")
        self.compose(False,"config","--quiet")
        self.compose(True,"up","-d","--wait","postgres")
        self.compose(True,"run","--rm","seed")
        self.compose(False,"up","-d","--build")
        self.login()
        self.compile("create")
        for q in queries:
            self.evaluate("create",q,create)
        if paired:
            # Snapshot both DBs with writers stopped. Restore the exact same
            # logical database before the second update, including native embeddings.
            self.compose(False,"stop","auto-ontology-frontend","auto-ontology","ingestion-service","pgadmin")
            dump=self.compose(False,"exec","-T","postgres","pg_dump","-U","postgres","-d","auto_ontology","--no-owner",capture=True)
            checkpoint=self.directory/"t0-native.sql"
            checkpoint.write_text(dump); checkpoint.chmod(0o600)
            digest=hashlib.sha256(checkpoint.read_bytes()).hexdigest()
            manifest=self.directory/"manifest.json"
            m=json.loads(manifest.read_text());m["paired_t0_sha256"]=digest;save(manifest,m)
        # Flag is disabled before delta; stop ingestion, update source, then recreate
        # ingestion so its first catalog pass sees the new table before compilation.
        self.compose(False,"stop","ingestion-service")
        self.compose(True,"exec","-T","postgres","psql","-X","-v","ON_ERROR_STOP=1","--single-transaction","-U","novaretail","-d","novaretail",stdin=(ROOT/"experiments/delta.sql").read_text())
        self.set_models(update)
        self.compose(False,"up","-d","--no-deps","--force-recreate","ingestion-service","auto-ontology")
        if paired: self.compose(False,"up","-d","--no-deps","auto-ontology-frontend","pgadmin")
        self.login()
        self.wait_ready()
        self.compile("update")
        for q in queries:
            self.evaluate("update",q,update)
        if paired:
            # Preserve first branch results, then restore T0 in the same private
            # stack. No source changes between branches after the shared delta.
            second=SUPER if update==LIGHT else LIGHT
            branch=self.directory.parent/f"mm-{'light' if create==LIGHT else 'super'}-{'light' if second==LIGHT else 'super'}-{secrets.token_hex(4)}"
            branch.mkdir()
            for f in self.directory.glob("create*"):
                if f.is_file(): (branch/f.name).write_bytes(f.read_bytes())
            m=json.loads((self.directory/"manifest.json").read_text())
            m["update"]=second;m["paired_parent"]=self.run;save(branch/"manifest.json",m)
            self.compose(False,"stop","auto-ontology-frontend","auto-ontology","ingestion-service","pgadmin")
            self.compose(False,"exec","-T","postgres","dropdb","-U","postgres","--force","auto_ontology")
            self.compose(False,"exec","-T","postgres","createdb","-U","postgres","auto_ontology")
            self.compose(False,"exec","-T","postgres","psql","-X","-v","ON_ERROR_STOP=1","-U","postgres","-d","auto_ontology",stdin=dump)
            self.set_models(second)
            self.compose(False,"up","-d","--no-deps","--force-recreate","ingestion-service","auto-ontology","auto-ontology-frontend","pgadmin")
            self.login();self.wait_ready()
            original=self.directory
            try:
                self.directory=branch
                self.compile("update")
                for q in queries: self.evaluate("update",q,second)
                self.mark("completed")
            finally:
                self.directory=original
        self.cleanup()
        self.mark("completed")

    @classmethod
    def recover(cls, run, args):
        self=cls.__new__(cls)
        self.run=run; self.args=args; self.directory=ROOT/"experiments/runs"/run
        self.network=run+"-net"; self.config=self.directory/"nvidia.env"; self.sourceenv=self.directory/"source.env"
        self.override=self.directory/"nvidia.override.yaml"; self.sourceoverride=self.directory/"source.override.yaml"
        def read(p): return dict(line.split("=",1) for line in p.read_text().splitlines() if "=" in line and not line.startswith("#"))
        n=read(self.config); d=read(self.sourceenv)
        self.owner=d["POSTGRES_PASSWORD"]; self.reader=d["READER_PASSWORD"]; self.admin=n["AUTO_ONTOLOGY_ADMIN_PASSWORD"]; self.dbpass=n["POSTGRES_PASSWORD"]; self.secret=n["AUTH_SECRET"]; self.key=n["DEFAULT_MODELS_API_KEY"]
        self.base=n["APP_URL"]; args.port=int(self.base.rsplit(":",1)[1]); args.scale=int(d["DATA_SCALE"])
        self.env=os.environ.copy()
        for k in list(self.env):
            if k.startswith(("POSTGRES_","READER_","DEFAULT_MODELS_","REASONING_","NON_REASONING_","EMBED_","RERANK_","AUTO_ONTOLOGY_")): self.env.pop(k)
        self.session=requests.Session(); self.session.trust_env=False
        return self

    def resume(self):
        m=json.loads((self.directory/"manifest.json").read_text()); self.args.repeats=m["repeats"]
        state=self.directory/"state.json"
        if state.exists() and json.loads(state.read_text()).get("phase")=="completed": raise RuntimeError("Run already completed")
        if not (self.directory/"create.zip").exists(): raise RuntimeError("Resume requires completed initial compilation")
        for q in m["queries"]:
            f=self.directory/("create-"+hashlib.sha256(q.encode()).hexdigest()[:10]+"-results.json")
            if not f.exists() or len(json.loads(f.read_text()))!=sum(c.get("phase")!="update" for c in CASES)*self.args.repeats: raise RuntimeError("Resume requires complete initial evaluations")
        rescore(self.directory)
        exists=self.gold("SELECT to_regclass('crm.support_cases') IS NOT NULL")=="t"
        if not exists:
            self.compose(False,"stop","ingestion-service")
            self.compose(True,"exec","-T","postgres","psql","-X","-v","ON_ERROR_STOP=1","--single-transaction","-U","novaretail","-d","novaretail",stdin=(ROOT/"experiments/delta.sql").read_text())
        self.set_models(m["update"])
        self.compose(False,"up","-d","--no-deps","--force-recreate","ingestion-service","auto-ontology")
        self.login(); self.wait_ready()
        if not (self.directory/"update.zip").exists(): self.compile("update")
        for q in m["queries"]: self.evaluate("update",q,m["update"])
        self.cleanup(); self.mark("completed")

    def cleanup(self):
        # Retain named volumes and local artifacts for audit; never delete existing lab.
        self.compose(False,"down")
        self.compose(True,"down")
        command("docker","network","rm",self.network)

def report(root):
    records=[]
    for manifest in sorted(root.glob("*/manifest.json")):
        m=json.loads(manifest.read_text())
        for f in sorted(manifest.parent.glob("*-results.json")):
            rows=json.loads(f.read_text())
            if not rows: continue
            for subset in ["all","existing","new"]:
                ids={c["id"] for c in CASES if (subset=="all" or (c.get("phase")=="update")== (subset=="new"))}
                selected=[r for r in rows if r["id"] in ids]
                if not selected: continue
                counts={s:sum(r["status"]==s for r in selected) for s in ["pass","semantic_fail","unverified","result_shape_error","technical_error","manual_review","fail","error"]}
                n=sum(v for k,v in counts.items() if k!="manual_review")
                records.append({"run":manifest.parent.name,"creation":m["creation"],"update":m["update"],"phase":f.name.split("-")[0],"query":rows[0]["query_model"],"subset":subset,**counts,"accuracy":counts["pass"]/n if n else ""})
    if records:
        with (root/"summary.csv").open("w") as f:
            w=csv.DictWriter(f,fieldnames=list(records[0]));w.writeheader();w.writerows(records)
    scan(root)
    generate_dashboard(root)
    return records

def rescore(directory):
    cases={c["id"]:c for c in CASES}
    for f in directory.glob("*-results.json"):
        rows=json.loads(f.read_text())
        backup=f.with_suffix(".original.json")
        if not backup.exists(): backup.write_bytes(f.read_bytes())
        save(f,[score(r,cases[r["id"]]) if r["id"] in cases else r for r in rows])

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--creation",choices=MODELS,default="super")
    p.add_argument("--update",choices=MODELS,default="light")
    p.add_argument("--query",choices=["light","super","both"],default="both")
    p.add_argument("--matrix",action="store_true")
    p.add_argument("--paired-matrix",action="store_true",help="Restore a common native T0 for both update branches")
    p.add_argument("--scale",type=int,choices=range(1,11),default=1)
    p.add_argument("--repeats",type=int,default=1)
    p.add_argument("--port",type=int,default=13000)
    p.add_argument("--timeout",type=int,default=7200)
    p.add_argument("--report-only",action="store_true")
    p.add_argument("--rescore", metavar="RUN")
    p.add_argument("--resume", metavar="RUN")
    p.add_argument("--status", metavar="RUN")
    a=p.parse_args()
    root=ROOT/"experiments/runs"
    root.mkdir(exist_ok=True)
    if a.rescore or a.resume or a.status:
        run=a.rescore or a.resume or a.status
        if not re.fullmatch(r"mm-[a-z]+-[a-z]+-[0-9a-f]{8}",run): p.error("invalid run id")
        directory=root/run
        if not directory.is_dir(): p.error("run not found")
        if a.rescore:
            rescore(directory); report(root); return
        if a.status:
            print((directory/"state.json").read_text() if (directory/"state.json").exists() else "Legacy run: no state marker")
            for f in sorted(directory.glob("*-results.json")): print(f.name,len(json.loads(f.read_text())))
            return
        lab=Lab.recover(run,a)
        try: lab.resume()
        except Exception:
            lab.mark("failed"); raise
        finally: report(root)
        return
    if a.report_only:
        print(json.dumps(report(root),indent=2));return
    if a.repeats<1 or a.timeout<1: p.error("positive repeats and timeout required")
    if not re.fullmatch(r"nvapi-[A-Za-z0-9_-]+",os.getenv("NVIDIA_API_KEY","")): p.error("export NVIDIA_API_KEY first")
    command("git","submodule","update","--init","--recursive")
    if command("git","-C",str(UP),"rev-parse","HEAD",capture=True).strip()!=PIN: raise RuntimeError("Unexpected upstream revision")
    combinations=[(c,"light") for c in MODELS] if a.paired_matrix else (list(itertools.product(MODELS,repeat=2)) if a.matrix else [(a.creation,a.update)])
    queries=[MODELS[q] for q in (MODELS if a.query=="both" else [a.query])]
    for c,u in combinations:
        name=f"mm-{c}-{u}-{secrets.token_hex(4)}"
        lab=Lab(name,a)
        print("Starting",name,flush=True)
        try:
            lab.execute(MODELS[c],MODELS[u],queries,paired=a.paired_matrix)
        except Exception:
            lab.mark("failed")
            print("Run failed; containers and artifacts retained:",name,flush=True)
            raise
        finally:
            report(root)

if __name__=="__main__":
    main()
