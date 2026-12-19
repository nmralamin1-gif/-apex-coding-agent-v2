import unittest

from apex.providers.tool_parser import parse_tool_calls
from apex.core.errors import ProviderError


class ToolParserTests(unittest.TestCase):

    def test_parse_valid_tool_call(self):
        result = parse_tool_calls([
            {
                "id": "call_123",
                "type": "function",
                "function": {
                    "name": "search_files",
                    "arguments": '{"query": "database"}',
                },
            }
        ])

        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].id, "call_123")
        self.assertEqual(result[0].name, "search_files")
        self.assertEqual(
            result[0].arguments,
            {"query": "database"},
        )

    def test_empty_tool_calls(self):
        self.assertEqual(parse_tool_calls(None), [])
        self.assertEqual(parse_tool_calls([]), [])

    def test_invalid_json_becomes_recoverable_tool_error(self):
        result = parse_tool_calls([
            {
                "id": "call_1",
                "function": {
                    "name": "search_files",
                    "arguments": "{invalid}",
                },
            }
        ])
        self.assertEqual(result[0].arguments, {})
        self.assertIn("invalid JSON", result[0].parse_error)

    def test_non_object_arguments_become_recoverable_tool_error(self):
        result = parse_tool_calls([
            {
                "id": "call_1",
                "function": {
                    "name": "search_files",
                    "arguments": '["not", "object"]',
                },
            }
        ])
        self.assertEqual(result[0].arguments, {})
        self.assertIn("JSON object", result[0].parse_error)

    def test_missing_function_name(self):
        with self.assertRaises(ProviderError):
            parse_tool_calls([
                {
                    "id": "call_1",
                    "function": {
                        "arguments": "{}",
                    },
                }
            ])

    def test_invalid_call_id(self):
        with self.assertRaises(ProviderError):
            parse_tool_calls([
                {
                    "function": {
                        "name": "search_files",
                        "arguments": "{}",
                    },
                }
            ])

    def test_non_list_input(self):
        with self.assertRaises(ProviderError):
            parse_tool_calls({})

    def test_non_string_non_object_arguments_become_recoverable_error(self):
        result = parse_tool_calls([
            {
                "id": "call_1",
                "function": {
                    "name": "search_files",
                    "arguments": None,
                },
            }
        ])
        self.assertEqual(result[0].arguments, {})
        self.assertIn("JSON object", result[0].parse_error)


if __name__ == "__main__":
    unittest.main()
