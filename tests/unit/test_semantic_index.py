import tempfile
import unittest
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.semantic_index import SemanticIndex


class SemanticIndexTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "main.py").write_text(
            "def calculate_total():\n"
            "    return 100\n\n"
            "class UserManager:\n"
            "    def create_user(self):\n"
            "        return True\n",
            encoding="utf-8",
        )

        (self.root / "service.py").write_text(
            "async def fetch_user():\n"
            "    return None\n",
            encoding="utf-8",
        )

        self.workspace = WorkspaceManager(root=self.root)
        self.index = SemanticIndex(workspace=self.workspace)

    def tearDown(self):
        self.temp.cleanup()

    def test_build_index(self):
        result = self.index.build()

        self.assertEqual(result["total_files"], 2)
        self.assertEqual(result["total_symbols"], 4)

    def test_search_exact_name(self):
        self.index.build()

        result = self.index.search("calculate_total")

        self.assertEqual(result["total_matches"], 1)
        self.assertEqual(result["results"][0]["score"], 100)

    def test_search_partial_name(self):
        self.index.build()

        result = self.index.search("calculate")

        self.assertEqual(result["total_matches"], 1)

    def test_filter_symbol_type(self):
        self.index.build()

        result = self.index.search(
            "user",
            symbol_type="class",
        )

        self.assertEqual(result["total_matches"], 1)
        self.assertEqual(result["results"][0]["name"], "UserManager")

    def test_get_symbol(self):
        self.index.build()

        result = self.index.get_symbol(
            "UserManager.create_user"
        )

        self.assertIsNotNone(result)
        self.assertEqual(result["type"], "function")

    def test_get_file_symbols(self):
        self.index.build()

        result = self.index.get_file_symbols("main.py")

        self.assertEqual(len(result), 3)

    def test_summary(self):
        self.index.build()

        result = self.index.summary()

        self.assertEqual(result["total_symbols"], 4)
        self.assertEqual(result["unique_names"], 4)

    def test_empty_query_rejected(self):
        self.index.build()

        with self.assertRaises(ValueError):
            self.index.search("")


if __name__ == "__main__":
    unittest.main()
