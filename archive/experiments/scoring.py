"""Strict SQL-evidence scoring; never infer numbers from prose."""
import json
from decimal import Decimal, InvalidOperation
ALIASES={
 "products":("total_products","product_count"),"stores":("physical_store_count","store_count"),
 "warehouses":("warehouse_count","total_warehouses"),"revenue":("net_revenue",),
 "margin":("gross_margin",),"omnichannel":("customers_both_channels","customers_both","omnichannel_customers"),
 "stock":("total_available_stock","available_stock"),"support":("support_cases","case_count"),
 "support_customers":("customer_count","support_customers")}
def scalar(rows, metric=None):
    for _ in range(5):
        if isinstance(rows,str):
            try: rows=json.loads(rows)
            except ValueError: return None
        elif isinstance(rows,list) and len(rows)==1 and isinstance(rows[0],str):
            rows=rows[0]
        else: break
    if not isinstance(rows,list) or len(rows)!=1: return None
    row=rows[0]
    if isinstance(row,dict):
        if len(row)==1: return next(iter(row.values()))
        matches=[v for k,v in row.items() if k.lower() in ALIASES.get(metric,())]
        return matches[0] if len(matches)==1 else None
    if isinstance(row,list) and len(row)==1: return row[0]
    return None
def equal_scalar(a,b):
    try:
        x,y=Decimal(str(a)),Decimal(str(b))
        return x.is_finite() and y.is_finite() and abs(x-y)<=Decimal("0.005")
    except (InvalidOperation,ValueError): return False
def score(row,case):
    row=dict(row)
    answer=row.get("answer")
    if not isinstance(answer,dict):
        row["status"]="technical_error"; return row
    if "manual" in case:
        row.update(status="manual_review",rubric=case["manual"]);return row
    actual=scalar(answer.get("sql_response_from_db"),case["id"])
    row["actual"]=actual
    if not answer.get("sql_code") or answer.get("sql_response_from_db") is None:
        row["status"]="unverified"
    elif actual is None:
        row["status"]="result_shape_error"
    else:
        row["status"]="pass" if equal_scalar(actual,row.get("expected")) else "semantic_fail"
    return row
