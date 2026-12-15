import unittest
from ontology_analysis import edge, evaluate, diff
class AnalysisTests(unittest.TestCase):
    def test_composite_order_and_direction(self):
        self.assertEqual(edge("pos.a.ticket,line","pos.b.id,no"),edge("pos.b.no,id","pos.a.line,ticket"))
    def test_unknown_not_wrong(self):
        m={"sources":[],"edges":[edge("crm.a.x","crm.b.y")],"fields":{},"unresolved":[]}
        r=evaluate(m,"create")
        self.assertEqual(len(r["unclassified"]),1)
        self.assertEqual(len(r["incorrect"]),0)
    def test_diff(self):
        a={"sources":[],"edges":[],"fields":{}}
        b={"sources":["crm.customers"],"edges":[edge("crm.a.x","crm.b.y")],"fields":{}}
        self.assertEqual(len(diff(a,b)["added_edges"]),1)
if __name__=="__main__": unittest.main()
