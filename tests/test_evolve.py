"""Pipeline de cambio y app de negocio: detección, compatibilidad de interfaz, publicación y composición."""
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge"), str(ROOT / "applications/campaign-copilot")]
import registry  # noqa: E402
from adapter import load_contract  # noqa: E402
from evolve import diff_schema, interface_breaks  # noqa: E402

BEFORE = {"inventory.stock_levels": {"sku": "text", "on_hand": "integer", "reserved": "integer"},
          "finance.item_costs": {"item_ref": "text"}}


class DiffTest(unittest.TestCase):
    def test_rename_detected(self):
        after = {"inventory.stock_levels": {"sku": "text", "on_hand": "integer", "reserved_units": "integer"},
                 "finance.item_costs": {"item_ref": "text"}, "crm.support_cases": {"case_id": "bigint"}}
        d = diff_schema(BEFORE, after)
        self.assertEqual(d["renamed_columns"], [["inventory.stock_levels", "reserved", "reserved_units"]])
        self.assertEqual(d["added_tables"], ["crm.support_cases"])
        self.assertEqual(d["added_columns"] + d["removed_columns"], [])

    def test_type_change_is_not_a_rename(self):
        after = {"inventory.stock_levels": {"sku": "text", "on_hand": "integer", "reserved_units": "numeric"}}
        d = diff_schema(BEFORE, after)
        self.assertEqual(d["renamed_columns"], [])
        self.assertEqual(d["removed_tables"], ["finance.item_costs"])
        self.assertEqual(d["removed_columns"], ["inventory.stock_levels.reserved"])


class InterfaceTest(unittest.TestCase):
    def test_same_columns_is_compatible(self):
        old = [{"kind": "metric", "name": "Available Stock", "ok": True, "columns": ["sku", "value"]}]
        self.assertEqual(interface_breaks(old, old), [])

    def test_changed_columns_break_consumers(self):
        old = [{"kind": "metric", "name": "Available Stock", "ok": True, "columns": ["sku", "value"]}]
        new = [{"kind": "metric", "name": "Available Stock", "ok": True, "columns": ["sku", "units"]}]
        self.assertEqual(len(interface_breaks(old, new)), 1)


class RegistryTest(unittest.TestCase):
    def test_publish_and_read_latest(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIsNone(registry.latest(d))
            registry.publish("1.0.0", {}, [], directory=d)
            doc = registry.publish("1.1.0", {}, [], directory=d)
            self.assertEqual(registry.latest(d)["version"], "1.1.0")
            self.assertEqual(doc["previous"], "1.0.0")
            self.assertIn("reserved_units", doc["metrics"]["Available Stock"]["sql"])

    def test_retired_metric_not_served(self):
        snap = registry.snapshot(load_contract(), "1.3.0")
        self.assertNotIn("Active Customers (Finance, 12 months)", snap["metrics"])
        self.assertEqual(registry.snapshot(load_contract(), "1.2.0")["metrics"]["Active Customers (Finance, 12 months)"]["status"],
                         "deprecated")


class PlaybookTest(unittest.TestCase):
    def setUp(self):
        os.environ.setdefault("NOVARETAIL_DSN", "host=invalid")
        import server
        self.server = server

    def test_playbook_only_uses_published_terms(self):
        """La app solo nombra métricas que existen en todas las versiones publicables."""
        contract = load_contract()
        for v in contract["versions"]:
            names = registry.snapshot(contract, v["version"])["metrics"]
            for step in self.server.PLAYBOOK["steps"]:
                self.assertIn(step["metric"], names, f"{step['metric']} en {v['version']}")

    def test_compose_wraps_metric_as_black_box(self):
        step = {"compute": "sum", "by": "sku", "latest": "snapshot_at", "only_candidates": True}
        sql, _ = self.server.compose(step, "SELECT sku, snapshot_at, 1 AS value FROM t")
        self.assertIn("FROM (SELECT sku, snapshot_at, 1 AS value FROM t) m", sql)
        self.assertIn("ANY(%(candidates)s)", sql)
        self.assertNotIn("stock_levels", sql)


if __name__ == "__main__":
    unittest.main()
