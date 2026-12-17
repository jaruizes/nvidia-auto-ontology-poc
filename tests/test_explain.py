"""Explicación de una consulta del agente con la ontología publicada (sin NVIDIA ni base de datos)."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "knowledge")]
from explain import explain  # noqa: E402

PUBLISHED = {
    "version": "1.0.0",
    "concepts": {"Invoice Line": {"source": "finance.invoice_lines"}, "Stock Item": {"source": "inventory.stock_items"},
                 "Online Product": {"source": "ecommerce.products"}},
    "relationships": [{"from": "inventory.stock_items.item_ref", "to": "finance.invoice_lines.item_ref"}],
    "metrics": {"Net Revenue": {"id": "net_revenue"}},
}
SQL = """WITH x AS (SELECT * FROM finance.invoice_lines)
SELECT p.name, SUM(il.amount) FROM x il
JOIN inventory.stock_items si ON il.item_ref = si.item_ref
JOIN ecommerce.products p ON si.sku = p.sku
JOIN ecommerce.order_items oi ON oi.product_id = p.product_id GROUP BY p.name"""


class ExplainTest(unittest.TestCase):
    def setUp(self):
        fks = [("ecommerce.order_items.product_id", "ecommerce.products.product_id")]
        answer = {"thoughts": "- Searching the data and writing SQL: Searching for: billing by product",
                  "custom_analyses_used": [{"id": "net_revenue", "name": "", "stage": "retrieved"}]}
        self.out = explain(SQL, PUBLISHED, fks, answer)

    def test_concepts_por_tabla_sin_ctes(self):
        concepts = {c["table"]: c["concept"] for c in self.out["concepts"]}
        self.assertEqual(concepts, {"finance.invoice_lines": "Invoice Line", "inventory.stock_items": "Stock Item",
                                    "ecommerce.products": "Online Product", "ecommerce.order_items": None})

    def test_clasifica_joins(self):
        kinds = {j["to"]: j["kind"] for j in self.out["joins"]}
        self.assertEqual(kinds["inventory.stock_items.item_ref"], "curated")  # a través de la CTE
        self.assertEqual(kinds["ecommerce.products.sku"], "inferred")
        self.assertEqual(kinds["ecommerce.products.product_id"], "physical")
        self.assertEqual(len(self.out["joins"]), 3)

    def test_metricas_y_pasos(self):
        self.assertEqual(self.out["metrics"], [{"name": "Net Revenue", "stage": "retrieved", "label": "Consultada, pero no usada"}])
        self.assertEqual(self.out["steps"], ["Busca en la ontología: billing by product"])

    def test_sql_invalido(self):
        self.assertIn("error", explain("SELEC FROM (", PUBLISHED))


if __name__ == "__main__":
    unittest.main()
