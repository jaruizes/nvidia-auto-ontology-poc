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
if __name__=="__main__": unittest.main()
