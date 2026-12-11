"""SQL evidence scoring with explicit qualitative review."""
from decimal import Decimal, InvalidOperation
import json
def scalar(value):
    for _ in range(5):
        if isinstance(value,str):
            try: value=json.loads(value)
            except ValueError: return None
        elif isinstance(value,list) and len(value)==1 and isinstance(value[0],str): value=value[0]
        else: break
    if not isinstance(value,list) or len(value)!=1: return None
    row=value[0]
    if isinstance(row,dict):
        if len(row)==1: return next(iter(row.values()))
        if "value" in row: return row["value"]
    if isinstance(row,list) and len(row)==1: return row[0]
    return None
def evaluate(case,answer,expected):
    if "manual" in case: return {"status":"manual_review","rubric":case["manual"]}
    if not answer.get("sql_code") or answer.get("sql_response_from_db") is None: return {"status":"unverified"}
    actual=scalar(answer["sql_response_from_db"])
    try:
        a,b=Decimal(str(actual)),Decimal(str(expected))
        if not a.is_finite() or not b.is_finite(): raise ValueError("Nonfinite")
    except (InvalidOperation,ValueError): return {"status":"result_shape_error","actual":actual}
    return {"status":"pass" if abs(a-b)<=Decimal("0.005") else "semantic_fail","actual":actual}
