import tempfile
import unittest
from pathlib import Path

from apex.intelligence.symbol_relationship_analyzer import (
    SymbolRelationshipAnalyzer,
)


class FakeWorkspace:
    def __init__(self, root):
        self.root = Path(root)

    def resolve(self, relative_path, must_exist=False):
        path = (self.root / relative_path).resolve()

        if must_exist and not path.exists():
            raise ValueError("File does not exist")

        if not path.is_relative_to(self.root.resolve()):
            raise ValueError("Path outside workspace")

        return path


class TestSymbolRelationshipAnalyzer(unittest.TestCase):

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        self.workspace = FakeWorkspace(self.root)
        self.analyzer = SymbolRelationshipAnalyzer(
            workspace=self.workspace
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_detects_relationships(self):
        source = """
class Base:
    pass

class Child(Base):
    @staticmethod
    def helper():
        pass

    def run(self):
        helper()

def caller():
    Child()
"""

        (self.root / "sample.py").write_text(
            source,
            encoding="utf-8",
        )

        symbols = [
            {
                "name": "Base",
                "qualified_name": "Base",
                "type": "class",
                "path": "sample.py",
            },
            {
                "name": "Child",
                "qualified_name": "Child",
                "type": "class",
                "path": "sample.py",
            },
            {
                "name": "helper",
                "qualified_name": "Child.helper",
                "type": "function",
                "path": "sample.py",
                "is_method": True,
            },
            {
                "name": "run",
                "qualified_name": "Child.run",
                "type": "function",
                "path": "sample.py",
                "is_method": True,
            },
            {
                "name": "caller",
                "qualified_name": "caller",
                "type": "function",
                "path": "sample.py",
            },
        ]

        result = self.analyzer.analyze(symbols)

        relation_types = {
            relation["type"]
            for relation in result["relations"]
        }

        self.assertIn("inherits", relation_types)
        self.assertIn("contains", relation_types)
        self.assertIn("calls", relation_types)
        self.assertIn("decorates", relation_types)

        self.assertEqual(result["error_count"], 0)

    def test_invalid_symbols_argument(self):
        with self.assertRaises(ValueError):
            self.analyzer.analyze("invalid")

    def test_missing_source_file(self):
        symbols = [
            {
                "name": "example",
                "qualified_name": "example",
                "type": "function",
                "path": "missing.py",
            }
        ]

        result = self.analyzer.analyze(symbols)

        self.assertEqual(result["total_relations"], 0)
        self.assertEqual(result["error_count"], 1)

    def test_syntax_error_file(self):
        (self.root / "broken.py").write_text(
            "def broken(:",
            encoding="utf-8",
        )

        symbols = [
            {
                "name": "broken",
                "qualified_name": "broken",
                "type": "function",
                "path": "broken.py",
            }
        ]

        result = self.analyzer.analyze(symbols)

        self.assertEqual(result["error_count"], 1)


    def test_nested_class_contains_immediate_parent_only(self):
        source = """
class Outer:
    class Inner:
        pass
"""
        (self.root / "nested.py").write_text(source, encoding="utf-8")

        symbols = [
            {"name": "Outer", "qualified_name": "Outer",
             "type": "class", "path": "nested.py"},
            {"name": "Inner", "qualified_name": "Outer.Inner",
             "type": "class", "path": "nested.py"},
        ]

        result = self.analyzer.analyze(symbols)
        contains = [
            r for r in result["relations"]
            if r["type"] == "contains"
        ]

        self.assertEqual(len(contains), 1)
        self.assertEqual(
            contains[0]["source"]["qualified_name"], "Outer"
        )

    def test_ambiguous_symbol_is_not_resolved(self):
        (self.root / "a.py").write_text(
            "def helper(): pass", encoding="utf-8"
        )
        (self.root / "b.py").write_text(
            "def helper(): pass", encoding="utf-8"
        )
        (self.root / "caller.py").write_text(
            "def caller(): helper()", encoding="utf-8"
        )

        symbols = [
            {"name": "helper", "qualified_name": "helper",
             "type": "function", "path": "a.py"},
            {"name": "helper", "qualified_name": "helper",
             "type": "function", "path": "b.py"},
            {"name": "caller", "qualified_name": "caller",
             "type": "function", "path": "caller.py"},
        ]

        result = self.analyzer.analyze(symbols)
        calls = [r for r in result["relations"] if r["type"] == "calls"]

        self.assertEqual(calls, [])

    def test_calls_and_references_are_separate(self):
        (self.root / "sample.py").write_text(
            "def target(): pass\ndef caller():\n    target\n    target()\n",
            encoding="utf-8",
        )

        symbols = [
            {"name": "target", "qualified_name": "target",
             "type": "function", "path": "sample.py"},
            {"name": "caller", "qualified_name": "caller",
             "type": "function", "path": "sample.py"},
        ]

        result = self.analyzer.analyze(symbols)
        types = [
            r["type"] for r in result["relations"]
            if r["source"]["qualified_name"] == "caller"
            and r["target"]["qualified_name"] == "target"
        ]

        self.assertIn("calls", types)
        self.assertIn("references", types)

    def test_cross_file_call(self):
        (self.root / "service.py").write_text(
            "def calculate(): pass", encoding="utf-8"
        )
        (self.root / "main.py").write_text(
            "def run(): calculate()", encoding="utf-8"
        )

        symbols = [
            {"name": "calculate", "qualified_name": "calculate",
             "type": "function", "path": "service.py"},
            {"name": "run", "qualified_name": "run",
             "type": "function", "path": "main.py"},
        ]

        result = self.analyzer.analyze(symbols)
        calls = [r for r in result["relations"] if r["type"] == "calls"]

        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["source"]["path"], "main.py")
        self.assertEqual(calls[0]["target"]["path"], "service.py")


if __name__ == "__main__":
    unittest.main()
