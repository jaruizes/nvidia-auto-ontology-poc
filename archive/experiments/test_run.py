import unittest
from run import parse_sse, scalar, equal_scalar
class Tests(unittest.TestCase):
    def test_sse(self):
        self.assertEqual(parse_sse(['data: {"type":"result","answer":{"sql_code":"SELECT 1"}}','data: [DONE]'])["sql_code"],"SELECT 1")
    def test_truncated(self):
        with self.assertRaises(RuntimeError): parse_sse(['data: {"type":"result","answer":{}}'])
    def test_scalar(self):
        self.assertEqual(scalar([{"count":3}]),3)
        self.assertEqual(scalar('[{"count":3}]'),3)
        self.assertIsNone(scalar([{"a":1,"b":2}]))
    def test_compare(self):
        self.assertTrue(equal_scalar("12.000","12"))
        self.assertFalse(equal_scalar("12","13"))
        self.assertFalse(equal_scalar(None,"0"))
    def test_real_nested(self):
        self.assertEqual(scalar(['[{"total_products":2500}]']),2500)
        self.assertEqual(scalar(['[{"gross_revenue":471672,"cogs":283003.2,"gross_margin":188668.8}]'],"margin"),188668.8)
        self.assertIsNone(scalar(['[{"customers_both":1},{"customers_both":1}]'],"omnichannel"))
    def test_status(self):
        from scoring import score
        case={"id":"products"}
        row={"expected":"2500","answer":{"sql_code":"SELECT 1","sql_response_from_db":['[{"total_products":2500}]']}}
        self.assertEqual(score(row,case)["status"],"pass")
        row["answer"]["sql_code"]=""
        self.assertEqual(score(row,case)["status"],"unverified")
if __name__=="__main__": unittest.main()
