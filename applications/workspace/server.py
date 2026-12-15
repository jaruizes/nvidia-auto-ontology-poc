"""Local synthetic business workspace. Bind loopback only; not production authentication."""
import os, sys, json, uuid
from datetime import date
from decimal import Decimal
from pathlib import Path
from contextlib import contextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import psycopg
from psycopg.rows import dict_row
from dotenv import dotenv_values
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"scripts"))
from lab_client import Client
cfg=dotenv_values(ROOT/".env")
app=FastAPI(title="NovaRetail Business Workspace")
@contextmanager
def db(write=False):
    with psycopg.connect(host="127.0.0.1",port=int(cfg.get("POSTGRES_PORT",5434)),dbname="novaretail",user="novaretail" if write else "ontology_reader",password=cfg["POSTGRES_PASSWORD" if write else "READER_PASSWORD"],row_factory=dict_row,connect_timeout=5) as conn:
        with conn.cursor() as cur:
            cur.execute("SET LOCAL statement_timeout='15s'")
            if not write: cur.execute("SET TRANSACTION READ ONLY")
            yield cur
@app.middleware("http")
async def local_only(request:Request,call_next):
    from starlette.responses import JSONResponse
    if request.headers.get("host") not in ("127.0.0.1:14200","localhost:14200"):
        return JSONResponse({"detail":"Local host only"},403)
    if request.method not in ("GET","HEAD","OPTIONS") and request.headers.get("origin") not in ("http://127.0.0.1:14200","http://localhost:14200"):
        return JSONResponse({"detail":"Same-origin writes only"},403)
    return await call_next(request)
@app.get("/")
def index(): return FileResponse(Path(__file__).with_name("index.html"))
@app.get("/api/dashboard")
def dashboard(start:date=date(2026,11,1),end:date=date(2026,12,1),snapshot:date=date(2026,12,31)):
    if start>=end: raise HTTPException(400,"Invalid period")
    with db() as c:
        c.execute("""SELECT
         (SELECT count(*) FROM crm.customers) customers,
         (SELECT count(*) FROM ecommerce.orders WHERE ordered_at >= %s AND ordered_at < %s) orders,
         (SELECT count(*) FROM crm.support_cases WHERE status='OPEN') open_cases,
         (SELECT coalesce(sum(on_hand-reserved),0) FROM inventory.stock_levels WHERE snapshot_at=%s) available_stock,
         (SELECT coalesce(sum(amount),0) FROM finance.invoices WHERE status='POSTED' AND posted_at >= %s AND posted_at < %s)
         -(SELECT coalesce(sum(amount),0) FROM finance.credit_notes WHERE status='POSTED' AND posted_at >= %s AND posted_at < %s) net_revenue,
         (SELECT coalesce(sum(l.amount-l.cost_amount),0) FROM finance.invoice_lines l JOIN finance.invoices i USING(invoice_id) WHERE i.status='POSTED' AND i.posted_at >= %s AND i.posted_at < %s)
         -(SELECT coalesce(sum(l.amount-l.cost_amount),0) FROM finance.credit_note_lines l JOIN finance.credit_notes n USING(credit_id) WHERE n.status='POSTED' AND n.posted_at >= %s AND n.posted_at < %s) gross_margin
         """,(start,end,snapshot,start,end,start,end,start,end,start,end))
        return c.fetchone()
@app.get("/api/customers")
def customers(q:str=""):
    with db() as c:
        c.execute("SELECT customer_id,name,segment,created_at FROM crm.customers WHERE customer_id ILIKE %s OR name ILIKE %s ORDER BY created_at DESC,customer_id LIMIT 100",("%"+q+"%","%"+q+"%"));return c.fetchall()
class Customer(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    segment:str=Field(min_length=1,max_length=40)
@app.post("/api/customers")
def create_customer(x:Customer):
    suffix=uuid.uuid4().hex;cid="CUST-"+suffix
    with db(True) as c:
        c.execute("INSERT INTO crm.customers VALUES (%s,%s,%s,CURRENT_DATE)",(cid,x.name,x.segment))
        c.execute("INSERT INTO ecommerce.users VALUES (%s,true)",("WEB-"+suffix,))
        c.execute("INSERT INTO crm.customer_identities VALUES (%s,%s,%s,%s)",(cid,"WEB-"+suffix,"CARD-"+suffix,"BILL-"+suffix))
    return {"customer_id":cid}
@app.get("/api/products")
def products(q:str=""):
    with db() as c:
        c.execute("SELECT product_id,name,sku FROM ecommerce.products WHERE product_id ILIKE %s OR name ILIKE %s ORDER BY product_id LIMIT 100",("%"+q+"%","%"+q+"%"));return c.fetchall()
@app.get("/api/orders")
def orders():
    with db() as c:
        c.execute("SELECT order_id,user_id,ordered_at,status,amount FROM ecommerce.orders ORDER BY order_id DESC LIMIT 100");return c.fetchall()
class Order(BaseModel):
    customer_id:str
    product_id:str
    quantity:int=Field(gt=0,le=1000)
    unit_net:Decimal=Field(gt=0,le=100000,decimal_places=2)
@app.post("/api/orders")
def create_order(x:Order):
    with db(True) as c:
        c.execute("SELECT i.web_ref FROM crm.customer_identities i JOIN ecommerce.users u ON u.user_id=i.web_ref WHERE i.customer_id=%s AND u.enabled",(x.customer_id,))
        rows=c.fetchall()
        if len(rows)!=1: raise HTTPException(400,"Customer has no unique enabled web identity")
        c.execute("SELECT product_id FROM ecommerce.products WHERE product_id=%s",(x.product_id,))
        if not c.fetchone(): raise HTTPException(400,"Unknown product")
        total=(x.unit_net*x.quantity*Decimal("1.21")).quantize(Decimal(".01"))
        c.execute("INSERT INTO ecommerce.orders(order_id,user_id,ordered_at,status,amount) VALUES(nextval('ecommerce.workspace_order_seq'),%s,CURRENT_DATE,'PENDING',%s) RETURNING order_id",(rows[0]["web_ref"],total))
        oid=c.fetchone()["order_id"]
        c.execute("INSERT INTO ecommerce.order_items VALUES(%s,1,%s,%s,%s,0.21)",(oid,x.product_id,x.quantity,x.unit_net))
    return {"order_id":oid,"status":"PENDING","amount":total}
@app.post("/api/orders/{oid}/cancel")
def cancel(oid:int):
    with db(True) as c:
        c.execute("UPDATE ecommerce.orders SET status='CANCELLED' WHERE order_id=%s AND status='PENDING' AND NOT EXISTS(SELECT 1 FROM ecommerce.payments WHERE order_id=%s) RETURNING order_id",(oid,oid))
        if not c.fetchone(): raise HTTPException(409,"Order not cancellable")
    return {"status":"CANCELLED"}
@app.get("/api/support")
def support():
    with db() as c:
        c.execute("SELECT case_id,customer_id,opened_at,status,subject FROM crm.support_cases ORDER BY case_id DESC LIMIT 100");return c.fetchall()
class Support(BaseModel):
    customer_id:str
    subject:str=Field(min_length=1,max_length=200)
@app.post("/api/support")
def create_support(x:Support):
    with db(True) as c:
        c.execute("SELECT 1 FROM crm.customers WHERE customer_id=%s",(x.customer_id,))
        if not c.fetchone(): raise HTTPException(400,"Unknown customer")
        c.execute("INSERT INTO crm.support_cases(case_id,customer_id,opened_at,status,subject) VALUES(nextval('crm.workspace_support_seq'),%s,CURRENT_DATE,'OPEN',%s) RETURNING case_id",(x.customer_id,x.subject));return c.fetchone()
@app.post("/api/support/{cid}/resolve")
def resolve_support(cid:int):
    with db(True) as c:
        c.execute("UPDATE crm.support_cases SET status='RESOLVED' WHERE case_id=%s AND status='OPEN' RETURNING case_id",(cid,))
        if not c.fetchone(): raise HTTPException(409,"Case not open")
    return {"status":"RESOLVED"}
@app.get("/api/knowledge")
def knowledge():
    contract=json.loads((ROOT/"knowledge/curated/novaretail.json").read_text())
    # El contrato tiene historial de versiones; la UI muestra la última.
    contract["version"]=max((v["version"] for v in contract["versions"]),key=lambda v:tuple(int(x) for x in v.split(".")))
    return contract
class Question(BaseModel):
    question:str=Field(min_length=1,max_length=2000)
@app.post("/api/ask")
def ask(q:Question):
    try:
        c=Client();c.login();return c.ask(q.question)
    except Exception: raise HTTPException(502,"NVIDIA query failed; inspect lab logs")
