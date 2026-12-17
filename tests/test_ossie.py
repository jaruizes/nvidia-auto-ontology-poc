"""El informe de ida y vuelta de Ossie distingue intacto, cambiado y perdido."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "knowledge")]
from adapter import at_version, load_contract  # noqa: E402
from ossie_compare import compare  # noqa: E402

GOV = [{"vendor_name": "NOVARETAIL_GOVERNANCE", "data": {"status": "active"}}]


def model(metric_expr=None, governance=True, synonyms=True, dataset_metric=True):
    ds = {"name": "finance_invoices", "source": "novaretail.finance.invoices", "description": "Invoices",
          "fields": [{"name": "amount", "expression": {"sql": "amount"}}]}
    if synonyms:
        ds["ai_context"] = {"synonyms": ["Invoice"]}
    if governance:
        ds["nonportable_extensions"] = GOV
    if dataset_metric:
        ds["metrics"] = [{"name": "posted_amount", "expression": {"sql": "SUM(amount)"}}]
    doc = {"datasets": [ds], "relationships": [], "metrics": [
        {"name": "net_revenue", "expression": metric_expr or {"sql": "AGG(finance_invoices.posted_amount)"},
         **({"nonportable_extensions": GOV} if governance else {})}]}
    return doc


class CompareTest(unittest.TestCase):
    def by_element(self, rows):
        return {r["element"]: r for r in rows}

    def test_identical_roundtrip(self):
        rows, lost = compare(model(), model())
        r = self.by_element(rows)
        self.assertEqual(lost, [])
        self.assertEqual((r["Métricas"]["intact"], r["Métricas"]["lost"]), (2, 0))
        self.assertEqual(r["Gobierno (versión, estado, responsable)"]["intact"], 1)

    def test_losses_and_broken_metric(self):
        after = model(metric_expr={"nonportable_dialects": [{"dialect": "ANSI_SQL", "expression": "AGG(finance_invoices.posted_amount)"}]},
                      governance=False, synonyms=False, dataset_metric=False)
        rows, lost = compare(model(), after)
        r = self.by_element(rows)
        self.assertEqual(lost, ["finance_invoices.posted_amount"])
        self.assertEqual(r["Métricas"]["changed"], 1)
        self.assertIn("rotas", r["Métricas"]["notes"])
        self.assertEqual(r["Sinónimos (ai_context)"]["lost"], 1)
        self.assertEqual(r["Gobierno (versión, estado, responsable)"]["lost"], 1)


class ContractOssieTest(unittest.TestCase):
    def test_every_metric_has_an_ossie_form_in_every_version(self):
        contract = load_contract()
        for v in [x["version"] for x in contract["versions"]]:
            for status, m in at_version(contract, v)["metrics"]:
                spec = m["ossie"]
                self.assertTrue(spec.get("query_dataset") or spec.get("datasets"), (v, m["id"]))
        stock = dict((m["id"], m) for _, m in at_version(contract, "1.1.0")["metrics"])["available_stock"]
        self.assertIn("reserved_units", stock["ossie"]["datasets"]["inventory.stock_levels"]["available_units"])


if __name__ == "__main__":
    unittest.main()
