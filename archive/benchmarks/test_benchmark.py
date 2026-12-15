import unittest
from runner import validate_sql, CASES
from evaluation import evaluate, scalar
from context import build
class BenchmarkTests(unittest.TestCase):
    def test_count(self):
        self.assertEqual(len(CASES),50)
        self.assertEqual(len({c["id"] for c in CASES}),50)
    def test_context_isolation(self):
        self.assertNotIn("Net revenue:",build("raw"))
        self.assertIn("Net revenue:",build("documented"))
        self.assertIn("benchmark_semantic",build("semantic-layer"))
    def test_sql(self):
        self.assertIn("SELECT",validate_sql("SELECT count(*) FROM crm.customers"))
        for q in ["DELETE FROM crm.customers","SELECT 1; SELECT 2","WITH x AS (DELETE FROM crm.customers RETURNING *) SELECT * FROM x","SELECT pg_sleep(10)","SELECT * FROM pg_catalog.pg_roles"]:
            with self.assertRaises(ValueError): validate_sql(q)
    def test_nested(self):
        self.assertEqual(scalar(['[{"value":5}]']),5)
        self.assertEqual(evaluate({"id":"x"},{"sql_code":"SELECT 5","sql_response_from_db":['[{"value":5}]']},"5")["status"],"pass")
    def test_manual(self):
        self.assertEqual(evaluate({"manual":"clarify"},{},None)["status"],"manual_review")
if __name__=="__main__": unittest.main()
