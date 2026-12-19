import tempfile
import unittest
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.context_retriever import ContextRetriever


class ContextRetrieverTests(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

        (self.root / "main.py").write_text(
            "import helpers\n\n"
            "def start():\n"
            "    return helpers.run()\n"
        )

        (self.root / "helpers.py").write_text(
            "def run():\n"
            "    return 'ok'\n"
        )

        self.workspace = WorkspaceManager(
            root=self.root
        )

        self.retriever = ContextRetriever(
            workspace=self.workspace
        )

    def tearDown(self):
        self.tmp.cleanup()

    def test_retrieve_target_context(self):
        result = self.retriever.retrieve("main.py")

        self.assertEqual(result["target"], "main.py")
        self.assertGreaterEqual(
            result["total_context_files"], 1
        )

    def test_retrieve_related_file(self):
        result = self.retriever.retrieve("main.py")

        paths = [
            item["path"]
            for item in result["contexts"]
        ]

        self.assertIn("helpers.py", paths)

    def test_filter_symbol(self):
        result = self.retriever.retrieve(
            "main.py",
            symbol_name="start",
        )

        self.assertEqual(len(result["symbols"]), 1)
        self.assertEqual(
            result["symbols"][0]["name"],
            "start",
        )

    def test_missing_symbol_rejected(self):
        with self.assertRaises(ValueError):
            self.retriever.retrieve(
                "main.py",
                symbol_name="missing",
            )

    def test_non_python_rejected(self):
        (self.root / "notes.txt").write_text("hello")

        with self.assertRaises(ValueError):
            self.retriever.retrieve("notes.txt")

    def test_workspace_escape_rejected(self):
        with self.assertRaises(Exception):
            self.retriever.retrieve("../outside.py")

    def test_retrieve_packed_preserves_source_metadata(self):
        result = self.retriever.retrieve_packed("main.py", query="start")
        self.assertGreaterEqual(result["packed_context"]["included"], 1)
        self.assertIn("main.py", result["packed_context"]["text"])

    def test_total_context_limit(self):
        retriever = ContextRetriever(
            workspace=self.workspace,
            max_total_chars=1000,
        )

        result = retriever.retrieve("main.py")

        self.assertLessEqual(
            result["total_chars"], 1000
        )


if __name__ == "__main__":
    unittest.main()
