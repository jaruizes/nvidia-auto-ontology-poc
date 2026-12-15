"""El contrato curado es coherente en todas sus versiones y el plan de NVIDIA respeta el ciclo de vida."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "knowledge"), str(ROOT / "scripts")]
from adapter import at_version, load_contract, managed_base, plan, state, vt  # noqa: E402


class ContractTest(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract()
        self.versions = [v["version"] for v in self.contract["versions"]]

    def test_versions_are_ordered_and_items_reference_known_versions(self):
        self.assertEqual(self.versions, sorted(self.versions, key=vt))
        for kind in ("concepts", "attributes", "metrics", "relationships"):
            for item in self.contract[kind]:
                for field in ("since", "deprecated_in", "retired_in"):
                    if item.get(field):
                        self.assertIn(item[field], self.versions, (kind, item, field))
                for rev in item.get("revisions", []):
                    self.assertGreater(vt(rev["version"]), vt(item["since"]))

    def test_unique_ids_and_replacements_exist(self):
        ids = [m["id"] for m in self.contract["metrics"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(len({c["source"] for c in self.contract["concepts"]}), len(self.contract["concepts"]))
        for m in self.contract["metrics"]:
            if m.get("replaced_by"):
                self.assertIn(m["replaced_by"], ids)
                self.assertTrue(m.get("deprecated_in"), "solo se sustituye lo deprecado")

    def test_lifecycle_states(self):
        m = next(x for x in self.contract["metrics"] if x["id"] == "active_customers_finance_12m")
        self.assertEqual([state(m, v) for v in self.versions], ["active", "active", "deprecated", "retired", "retired"])
        new = next(x for x in self.contract["metrics"] if x["id"] == "active_customers_finance_6m")
        self.assertEqual(state(new, "1.1.0"), "absent")

    def test_revisions_follow_schema_change(self):
        stock = lambda v: dict(at_version(self.contract, v)["metrics"])
        sql = {v: next(m["sql"] for s, m in at_version(self.contract, v)["metrics"] if m["id"] == "available_stock") for v in self.versions}
        self.assertIn("on_hand-reserved AS", sql["1.0.0"])
        self.assertIn("reserved_units", sql["1.1.0"])
        self.assertTrue(stock)

    def test_managed_names(self):
        self.assertEqual(managed_base("NovaRetail: Net Revenue"), "Net Revenue")
        self.assertEqual(managed_base("NovaRetail [DEPRECATED 1.2.0]: Net Revenue"), "Net Revenue")
        self.assertIsNone(managed_base("Revenue"))


class FakeClient:
    """NVIDIA en memoria: un término por tabla, sin atributos de columna, con métricas opcionales."""

    def __init__(self, contract, sql_attributes=None):
        self.tables = sorted({c["source"] for c in contract["concepts"]} | {a["source"] for a in contract["attributes"]} | {m["source"] for m in contract["metrics"]})
        self.sql_attributes = sql_attributes or {}

    def tid(self, table):
        return "t-" + table.replace(".", "-")

    def api(self, method, path, **kw):
        class R:
            def __init__(self, body): self.body = body
            def json(self): return self.body
        return R({"terms": [{"id": self.tid(t)} for t in self.tables]})

    def data(self, path):
        parts = path.split("/")
        if path.startswith("/api/exploration/terms/"):
            table = next(t for t in self.tables if self.tid(t) == parts[4])
            schema, name = table.split(".")
            return {"tables": [{"database_name": "novaretail", "schema_name": schema, "name": name, "relationship_types": ["REPRESENTS"]}]}
        if path.endswith("/column-attributes"):
            return [{"id": "ca-" + c, "source_column": c} for c in ("cost_amount",)]
        if path.endswith("/sql-attributes"):
            return self.sql_attributes.get(parts[3], [])
        return {"description": None, "description_certified": False}


class PlanTest(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract()

    def test_first_version_creates_metrics_without_certifying(self):
        ops = plan(FakeClient(self.contract), "1.0.0", certify=False, contract=self.contract)
        created = [o for o in ops if o[0] == "POST"]
        self.assertEqual(len(created), 8)
        self.assertFalse(any(o[2].get("certified") for o in ops if o[0] == "CERTIFY"))
        self.assertFalse(any("Support" in o[3] for o in ops), "support_cases aún no existe en 1.0.0")

    def test_deprecation_renames_uncertifies_and_tags(self):
        client = FakeClient(self.contract, {"t-crm-customers": [
            {"id": "a1", "name": "NovaRetail: Active Customers (Finance, 12 months)", "certified": True,
             "description": "x", "expression": "x"}]})
        ops = [o for o in plan(client, "1.2.0", certify=True, contract=self.contract) if "12 months" in o[3]]
        kinds = [o[0] for o in ops]
        self.assertEqual(kinds, ["PUT", "CERTIFY", "TAG"])
        self.assertTrue(ops[0][2]["name"].startswith("NovaRetail [DEPRECATED 1.2.0]"))
        self.assertIn("6 months", ops[0][2]["description"])
        self.assertFalse(ops[1][2]["certified"])

    def test_retirement_deletes(self):
        client = FakeClient(self.contract, {"t-crm-customers": [
            {"id": "a1", "name": "NovaRetail [DEPRECATED 1.2.0]: Active Customers (Finance, 12 months)", "certified": False}]})
        ops = [o for o in plan(client, "1.3.0", contract=self.contract) if "12 months" in o[3]]
        self.assertEqual([o[0] for o in ops], ["DELETE"])


if __name__ == "__main__":
    unittest.main()
