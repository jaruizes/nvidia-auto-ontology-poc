"""Detección de deriva y diferencias entre snapshots, sin NVIDIA."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "enrichment")]
from adapter import at_version, load_contract  # noqa: E402
from lifecycle import diff, drift  # noqa: E402


def term(table, description, attrs=(), certified=False, name=None):
    return {"id": "t-" + table, "name": name or table, "description": description, "description_certified": certified,
            "certification": None, "tags": [], "tables": [table], "sql_attributes": list(attrs)}


class LifecycleTest(unittest.TestCase):
    def setUp(self):
        self.contract = load_contract()

    def healthy(self, version):
        view = at_version(self.contract, version)
        terms = {}
        for status, c in view["concepts"]:
            if status != "retired":
                terms[c["source"]] = term(c["source"], c["description"], certified=True)
        for status, m in view["metrics"]:
            if status in ("active", "deprecated"):
                name = "NovaRetail: " + m["name"] if status == "active" else f"NovaRetail [DEPRECATED {m['deprecated_in']}]: {m['name']}"
                terms.setdefault(m["source"], term(m["source"], "auto"))["sql_attributes"].append(
                    {"name": name, "expression": m["sql"], "certified": status == "active"})
        return list(terms.values()), set(terms)

    def test_healthy_state_has_no_findings(self):
        inv, tables = self.healthy("1.0.0")
        self.assertEqual(drift(None, "1.0.0", inv, tables)["findings"], [])

    def test_overwritten_curation_and_orphans_are_found(self):
        inv, tables = self.healthy("1.0.0")
        inv[0]["description"] = "Auto-generated description"
        inv.append(term("finance.legacy", "auto"))
        kinds = {f["kind"] for f in drift(None, "1.0.0", inv, tables)["findings"]}
        self.assertEqual(kinds, {"curation_overwritten", "orphan_term"})

    def test_schema_change_requires_new_contract(self):
        inv, tables = self.healthy("1.0.0")
        kinds = {f["kind"] for f in drift(None, "1.1.0", inv, tables | {"crm.support_cases"})["findings"]}
        self.assertIn("missing_term", kinds)
        self.assertIn("metric_sql_outdated", kinds)

    def test_diff(self):
        a, _ = self.healthy("1.0.0")
        b = [dict(t) for t in a[1:]] + [term("crm.support_cases", "auto")]
        b[0]["description_certified"] = False
        d = diff(a, b)
        self.assertEqual(d["added_terms"], ["crm.support_cases"])
        self.assertEqual(len(d["removed_terms"]), 1)
        self.assertEqual(len(d["certification_lost"]), 1)


if __name__ == "__main__":
    unittest.main()
