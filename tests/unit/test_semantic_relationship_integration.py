import tempfile
import unittest
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.semantic_index import SemanticIndex


class SemanticRelationshipIntegrationTests(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "service.py").write_text(
            "def calculate():\n"
            "    return 100\n",
            encoding="utf-8",
        )

        (self.root / "main.py").write_text(
            "from service import calculate\n\n"
            "def run():\n"
            "    calculate()\n",
            encoding="utf-8",
        )

        workspace = WorkspaceManager(root=self.root)
        self.index = SemanticIndex(workspace=workspace)

    def tearDown(self):
        self.temp.cleanup()

    def test_build_creates_relationship_index(self):
        result = self.index.build()

        self.assertGreaterEqual(result["relationship_count"], 1)
        self.assertEqual(result["relationship_error_count"], 0)

    def test_get_outgoing_relationships(self):
        self.index.build()

        result = self.index.get_relationships(
            "run",
            direction="outgoing",
        )

        self.assertGreaterEqual(result["total_matches"], 1)
        self.assertEqual(
            result["results"][0]["type"],
            "calls",
        )

    def test_get_incoming_relationships(self):
        self.index.build()

        result = self.index.get_relationships(
            "calculate",
            direction="incoming",
        )

        self.assertGreaterEqual(result["total_matches"], 1)

    def test_filter_relationship_type(self):
        self.index.build()

        result = self.index.get_relationships(
            "run",
            relation_type="calls",
        )

        self.assertTrue(
            all(item["type"] == "calls" for item in result["results"])
        )

    def test_invalid_direction_rejected(self):
        with self.assertRaises(ValueError):
            self.index.get_relationships(
                "run",
                direction="invalid",
            )

    def test_empty_symbol_rejected(self):
        with self.assertRaises(ValueError):
            self.index.get_relationships("")

    def test_old_search_api_still_works(self):
        self.index.build()

        result = self.index.search("calculate")

        self.assertEqual(result["total_matches"], 1)


if __name__ == "__main__":
    unittest.main()
