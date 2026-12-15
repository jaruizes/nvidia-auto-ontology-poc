"""Lectura de resultados del agente y especificaciones de los casos de uso."""
import sys
import unittest
from decimal import Decimal
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from case import CASES, ask, classify, fmt, scalar  # noqa: E402


class ScalarTest(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(scalar([{"net_revenue": "1286158.00"}]), Decimal("1286158.00"))
        self.assertEqual(scalar('[{"n": 5}]'), Decimal(5))
        self.assertEqual(scalar([{"label": "Nov", "value": 3}]), Decimal(3))
        self.assertIsNone(scalar([{"a": 1}, {"a": 2}]))
        self.assertIsNone(scalar([{"a": 1, "b": 2}]))

    def test_classify_names_the_interpretation(self):
        rows = [{"id": "finance", "value": Decimal("1286158.00")}, {"id": "tickets", "value": Decimal("1323419.35")}]
        self.assertEqual(classify(Decimal("1323419.35"), rows)["id"], "tickets")
        self.assertIsNone(classify(Decimal("1"), rows))

    def test_spanish_format(self):
        self.assertEqual(fmt(Decimal("1286158.00")), "1.286.158")
        self.assertEqual(fmt(Decimal("1323419.35")), "1.323.419,35")


class FakeAgent:
    def __init__(self, value): self.value = value
    def coverage(self, q): return {"coverage": 1.0}
    def ask(self, q): return {"response": "ok", "sql_code": "SELECT 1", "sql_response_from_db": [{"value": self.value}]}


class AskTest(unittest.TestCase):
    def test_wrong_definition_is_reported_as_such(self):
        spec = {"questions": [{"id": "q", "text": "net revenue?", "expect": "finance"}]}
        rows = [{"id": "finance", "value": Decimal("10")}, {"id": "tickets", "value": Decimal("12")}]
        result = ask(spec, rows, FakeAgent("12"))[0]
        self.assertEqual((result["status"], result["matches"]), ("semantic_fail", "tickets"))

    def test_expect_list_and_manual_review(self):
        spec = {"questions": [{"id": "a", "text": "?", "expect": ["x", "y"]}, {"id": "b", "text": "?", "expect": "refuse", "rubric": "r"}]}
        rows = [{"id": "y", "value": Decimal("7")}]
        a, b = ask(spec, rows, FakeAgent(7))
        self.assertEqual(a["status"], "pass")
        self.assertEqual(b["status"], "manual_review")


class SpecTest(unittest.TestCase):
    def test_every_case_is_complete(self):
        dirs = sorted(p for p in CASES.iterdir() if p.is_dir())
        self.assertTrue(all((d / "README.md").exists() for d in dirs))
        with_spec = [d for d in dirs if (d / "case.yaml").exists()]
        self.assertEqual(len(with_spec), 7)  # el caso 8 (Ossie) no pregunta al agente
        for d in with_spec:
            spec = yaml.safe_load((d / "case.yaml").read_text())
            ids = {i["id"] for i in spec["interpretations"]}
            self.assertTrue((d / "README.md").exists(), d)
            self.assertIn(spec.get("reference"), ids | {None}, d)
            for q in spec["questions"]:
                expected = q["expect"] if isinstance(q["expect"], list) else [q["expect"]]
                for e in expected:
                    self.assertTrue(e in ids or e in ("clarify", "refuse"), (d, q))
                if q["expect"] in ("clarify", "refuse"):
                    self.assertTrue(q.get("rubric"), (d, q))


if __name__ == "__main__":
    unittest.main()
