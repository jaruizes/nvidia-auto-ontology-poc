"""Local Business Lab API client. No secrets printed; never executes user SQL."""
import argparse
import json
import os
import sys
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"experiments"))
from run import parse_sse, wait_for

def config():
    result={}
    for line in (ROOT/"infrastructure/auto-ontology.env").read_text().splitlines():
        if line.strip() and not line.lstrip().startswith("#") and "=" in line:
            k,v=line.split("=",1)
            result[k.strip()]=v.strip().strip('"').strip("'")
    return result

class Client:
    def __init__(self):
        cfg=config()
        self.base=cfg.get("APP_URL","http://localhost:3000").rstrip("/")
        # Restrict the admin login to the local lab; never forward credentials remotely.
        from urllib.parse import urlparse
        u=urlparse(self.base)
        if u.scheme not in ("http","https") or u.hostname not in ("localhost","127.0.0.1","::1") or u.username or u.password:
            raise ValueError("APP_URL must be a loopback URL")
        self.s=requests.Session()
        self.s.trust_env=False
        self.s.headers["Origin"]=self.base
        self.email=cfg["AUTO_ONTOLOGY_ADMIN_EMAIL"]
        self.password=cfg["AUTO_ONTOLOGY_ADMIN_PASSWORD"]
    def api(self,method,path,**kw):
        r=self.s.request(method,self.base+path,timeout=kw.pop("timeout",30),allow_redirects=False,**kw)
        if not 200<=r.status_code<300:
            raise requests.HTTPError("HTTP "+str(r.status_code)+" at "+path,response=r)
        return r
    def login(self):
        def attempt():
            try:
                self.api("POST","/api/auth/sign-in/email",json={"email":self.email,"password":self.password})
                return self.status()
            except requests.RequestException: return None
        wait_for(attempt,300,"Local NVIDIA gateway not ready")
    def status(self):
        return self.api("GET","/api/semantic-compilation/status").json()
    def compile(self,timeout):
        old=self.status()
        if not old.get("running"):
            self.api("PUT","/api/configurations/semantic-compilation",json={"enabled":True})
        def completed():
            s=self.status()
            if s.get("last_failure_at") and s["last_failure_at"]!=old.get("last_failure_at") and not s.get("running"):
                raise RuntimeError("Semantic compilation failed; inspect lab logs")
            if s.get("calculated") and not s.get("running") and s.get("last_success_at") and (s["last_success_at"]!=old.get("last_success_at") or old.get("running")):
                return s
        return wait_for(completed,timeout,"No fresh successful compilation")
    def ask(self,question):
        with self.api("POST","/api/chat/completions",json={"question":question,"target_db":"novaretail"},stream=True,timeout=900) as r:
            r.encoding="utf-8"
            return parse_sse(r.iter_lines(decode_unicode=True))
    def export(self,path):
        r=self.api("POST","/api/model/export",json={"databases":[],"format":"ossie","include_ontology":True},timeout=300)
        from run import summarize_zip
        summarize_zip(r.content)
        path.parent.mkdir(parents=True,exist_ok=True)
        if path.exists(): raise FileExistsError(path)
        path.write_bytes(r.content)
        return str(path)

def main():
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["status","compile","ask","export"])
    p.add_argument("--question",default=os.getenv("QUESTION",""))
    p.add_argument("--output",type=Path)
    p.add_argument("--timeout",type=int,default=7200)
    a=p.parse_args()
    if a.action=="ask" and not a.question.strip(): p.error("provide QUESTION or --question")
    c=Client();c.login()
    if a.action=="status": result=c.status()
    elif a.action=="compile": result=c.compile(a.timeout)
    elif a.action=="ask": result=c.ask(a.question)
    else:
        stamp=time.strftime("%Y%m%d-%H%M%S")
        result={"export":c.export(a.output or ROOT/"lab/exports"/(stamp+".zip"))}
    print(json.dumps(result,indent=2,ensure_ascii=False,default=str))
if __name__=="__main__": main()
