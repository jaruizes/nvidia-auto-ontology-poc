import unittest
from adapter import knowledge
class ContractTest(unittest.TestCase):
    def test_unique(self):
        k=knowledge()
        self.assertEqual(len({x["source"] for x in k["concepts"]}),len(k["concepts"]))
        self.assertEqual(len({x["id"] for x in k["metrics"]}),len(k["metrics"]))
    def test_no_certification_claim(self):
        self.assertEqual(knowledge()["status"],"proposed")
if __name__=="__main__":unittest.main()
