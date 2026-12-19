import unittest

from apex.intelligence.query_parser import QueryParser


class QueryParserTests(unittest.TestCase):
    def setUp(self):
        self.parser = QueryParser()

    def test_plain_query(self):
        result = self.parser.parse("calculate total")

        self.assertEqual(result["query"], "calculate total")
        self.assertEqual(result["filters"], {})

    def test_type_filter(self):
        result = self.parser.parse("type:function calculate")

        self.assertEqual(result["query"], "calculate")
        self.assertEqual(
            result["filters"]["type"],
            "function",
        )

    def test_file_filter(self):
        result = self.parser.parse("file:service.py fetch")

        self.assertEqual(result["query"], "fetch")
        self.assertEqual(
            result["filters"]["file"],
            "service.py",
        )

    def test_path_filter(self):
        result = self.parser.parse("path:src/ calculate")

        self.assertEqual(result["filters"]["path"], "src/")

    def test_multiple_filters(self):
        result = self.parser.parse(
            "type:function file:service.py fetch"
        )

        self.assertEqual(
            result["filters"],
            {
                "type": "function",
                "file": "service.py",
            },
        )
        self.assertEqual(result["query"], "fetch")

    def test_quoted_query(self):
        result = self.parser.parse('"calculate total"')

        self.assertEqual(result["query"], "calculate total")

    def test_invalid_type(self):
        with self.assertRaises(ValueError):
            self.parser.parse("type:unknown test")

    def test_empty_filter(self):
        with self.assertRaises(ValueError):
            self.parser.parse("type: test")

    def test_duplicate_filter(self):
        with self.assertRaises(ValueError):
            self.parser.parse(
                "type:function type:class test"
            )

    def test_empty_query(self):
        with self.assertRaises(ValueError):
            self.parser.parse("")


if __name__ == "__main__":
    unittest.main()
