
import tempfile
import unittest
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.semantic_index import SemanticIndex


class SemanticQueryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        workspace = WorkspaceManager(root=self.root)

        (self.root / "src").mkdir()
        (self.root / "src_backup").mkdir()

        (self.root / "src" / "main.py").write_text(
            """
def calculate_total():
    return 10

class PaymentService:
    def process_payment(self):
        return True
""",
            encoding="utf-8",
        )

        (self.root / "src" / "utils.py").write_text(
            """
def validate_input():
    return True

async def fetch_data():
    return []
""",
            encoding="utf-8",
        )

        (self.root / "src_backup" / "main.py").write_text(
            """
def calculate_backup():
    return 20
""",
            encoding="utf-8",
        )

        self.index = SemanticIndex(workspace=workspace)
        self.index.build(".")

    def tearDown(self):
        self.temp.cleanup()

    def test_filter_function_type(self):
        result = self.index.search_query("type:function")

        self.assertGreater(result["total_matches"], 0)
        self.assertTrue(
            all(item["type"] == "function" for item in result["results"])
        )

    def test_filter_class_type(self):
        result = self.index.search_query("type:class")

        self.assertEqual(result["total_matches"], 1)
        self.assertEqual(result["results"][0]["name"], "PaymentService")

    def test_filter_exact_filename(self):
        result = self.index.search_query("file:utils.py")

        self.assertEqual(result["total_matches"], 2)
        self.assertTrue(
            all(item["path"].endswith("utils.py") for item in result["results"])
        )

    def test_filter_path_directory_boundary(self):
        result = self.index.search_query("path:src/")

        self.assertGreater(result["total_matches"], 0)
        self.assertTrue(
            all(item["path"].startswith("src/") for item in result["results"])
        )
        self.assertFalse(
            any(item["path"].startswith("src_backup/") for item in result["results"])
        )

    def test_combined_filters(self):
        result = self.index.search_query(
            "type:function path:src/ calculate"
        )

        self.assertEqual(result["total_matches"], 1)
        self.assertEqual(result["results"][0]["name"], "calculate_total")

    def test_filter_only_query(self):
        result = self.index.search_query("type:class")

        self.assertEqual(result["parsed_query"], "")
        self.assertEqual(result["total_matches"], 1)

    def test_limit_is_respected(self):
        result = self.index.search_query("type:function", limit=1)

        self.assertEqual(len(result["results"]), 1)

    def test_plain_query_compatibility(self):
        old_result = self.index.search("calculate")
        new_result = self.index.search_query("calculate")

        self.assertEqual(
            old_result["total_matches"],
            new_result["total_matches"],
        )


if __name__ == "__main__":
    unittest.main()
