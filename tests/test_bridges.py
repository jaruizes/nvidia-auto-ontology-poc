"""Puentes curados como FK semánticas en el modelo nativo de NVIDIA (sin llamar a NVIDIA)."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
from adapter import load_contract  # noqa: E402
from bridges import plan  # noqa: E402

SCHEMAS = ROOT / "infrastructure/auto-ontology/auto_ontology/server/model_interchange/schemas.py"
KEYS = {"crm.customer_identities.card_ref", "crm.customer_identities.web_ref", "crm.customer_identities.billing_ref",
        "ecommerce.users.user_id", "pos.tickets.ticket_id"}


def table(tid, name, cols):
    return {"id": tid, "name": name, "pk": [], "columns": [{"id": f"{tid}.{c}", "name": c} for c in cols]}


def document():
    return {
        "data_layer": {"databases": [{"id": "db", "dialect": "postgresql", "schemas": [
            {"id": "crm", "name": "crm", "database_name": "novaretail",
             "tables": [table("ci", "customer_identities", ["customer_id", "web_ref", "card_ref", "billing_ref"])]},
            {"id": "ecom", "name": "ecommerce", "database_name": "novaretail", "tables": [table("users", "users", ["user_id"])]},
            {"id": "pos", "name": "pos", "database_name": "novaretail", "tables": [table("tickets", "tickets", ["ticket_id", "card_ref"])]},
        ]}], "foreign_keys": [], "joins": []},
        "semantic_layer": {"terms": [
            {"id": "t-ci", "name": "Customer Identity", "represents": ["ci"],
             "columns_attributes": [{"id": "a-card", "name": "Card Ref", "column_id": "ci.card_ref"}]},
            {"id": "t-users", "name": "User", "represents": ["users"], "columns_attributes": []},
            {"id": "t-tickets", "name": "Tickets", "represents": ["tickets"], "columns_attributes": []},
        ], "semantic_fks": []},
    }


class BridgePlanTest(unittest.TestCase):
    def setUp(self):
        self.doc, self.report = plan(document(), load_contract(), "1.0.0", KEYS)
        self.by_bridge = {r["bridge"]: r for r in self.report}

    def test_store_ticket_points_to_identity_key(self):
        """card_ref es clave en la tabla de identidades: la FK va de tickets hacia ella."""
        r = self.by_bridge["crm.customer_identities.card_ref → pos.tickets.card_ref"]
        self.assertEqual(r["action"], "add")
        self.assertIn({"column_attribute_id": "a-card", "column_id": "tickets.card_ref", "use_in_join_paths": True},
                      self.doc["semantic_layer"]["semantic_fks"])

    def test_missing_attribute_is_created_on_key_term(self):
        r = self.by_bridge["crm.customer_identities.web_ref → ecommerce.users.user_id"]
        self.assertTrue(r["new_attribute"])
        users = next(t for t in self.doc["semantic_layer"]["terms"] if t["name"] == "User")
        self.assertEqual(users["columns_attributes"][0]["column_id"], "users.user_id")

    def test_unknown_columns_are_reported_not_invented(self):
        r = self.by_bridge["crm.customer_identities.billing_ref → finance.invoices.billing_ref"]
        self.assertEqual(r["action"], "error")

    def test_input_is_not_modified_and_second_run_is_idempotent(self):
        original = document()
        plan(original, load_contract(), "1.0.0", KEYS)
        self.assertEqual(original, document())
        _, again = plan(self.doc, load_contract(), "1.0.0", KEYS)
        self.assertFalse([r for r in again if r["action"] == "add"])

    def test_retired_bridge_is_not_added(self):
        _, report = plan(document(), load_contract(), "1.3.0", KEYS)
        r = next(r for r in report if "item_costs" in r["bridge"])
        self.assertEqual(r["action"], "skip")

    @unittest.skipUnless(SCHEMAS.exists(), "submódulo de NVIDIA no inicializado")
    def test_output_validates_against_nvidia_schema(self):
        spec = importlib.util.spec_from_file_location("nvidia_model_schemas", SCHEMAS)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
        mod.AutoOntologyModelDocument.model_validate(self.doc)


if __name__ == "__main__":
    unittest.main()
