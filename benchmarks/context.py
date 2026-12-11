"""Context representations, deliberately excluding test cases and Gold SQL."""
import json, zipfile
from pathlib import Path
import yaml
ROOT=Path(__file__).resolve().parents[1]
def build(strategy, archive=None):
    schema=(ROOT/"data/schema.sql").read_text()
    # Only physical CREATE TABLE definitions, never reference rules or comments.
    physical="\n".join(line for line in schema.splitlines() if line.startswith("CREATE TABLE "))
    if strategy=="raw": return physical
    if strategy=="documented": return physical+"\n"+(ROOT/"docs/business-rules.md").read_text()
    if strategy=="semantic-layer":
        return build("documented")+"\n"+(ROOT/"benchmarks/semantic_layer/views.sql").read_text()+"\n"+(ROOT/"benchmarks/semantic_layer/metrics.json").read_text()
    if strategy=="ossie":
        with zipfile.ZipFile(archive) as z:
            docs={}
            for name in ("semantic_model.yaml","ontology.yaml","mapping.yaml"):
                matches=[n for n in z.namelist() if Path(n).name==name]
                if len(matches)!=1: raise ValueError("Missing or duplicate "+name)
                d=yaml.safe_load(z.read(matches[0]))
                d.pop("custom_extensions",None)
                docs[name]=d
        return physical+"\n"+json.dumps(docs,default=str,ensure_ascii=False)
    raise ValueError(strategy)
