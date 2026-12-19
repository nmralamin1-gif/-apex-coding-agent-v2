import tempfile
import unittest
from pathlib import Path

from apex.execution.workspace import WorkspaceManager
from apex.intelligence.project_scanner import ProjectScanner
from apex.intelligence.language_detector import (
    detect_language,
    analyze_languages,
)
from apex.intelligence.project_mapper import map_project
from apex.intelligence.symbol_indexer import SymbolIndexer


class CodeIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workspace = WorkspaceManager(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def test_scanner_finds_source_files(self):
        (self.root / "main.py").write_text("print('hello')")
        result = ProjectScanner(self.workspace).scan()

        self.assertEqual(result["total_files"], 1)
        self.assertEqual(result["files"][0]["path"], "main.py")

    def test_scanner_ignores_venv(self):
        ignored = self.root / ".venv"
        ignored.mkdir()
        (ignored / "hidden.py").write_text("secret")

        result = ProjectScanner(self.workspace).scan()
        self.assertEqual(result["total_files"], 0)


    def test_scanner_ignores_apex_backups(self):
        backup = self.root / ".apex_backups"
        backup.mkdir()
        (backup / "old.py.file.bak").write_text("secret backup")
        (backup / "hidden.py").write_text("def hidden(): pass")
        result = ProjectScanner(self.workspace).scan()
        self.assertEqual(result["total_files"], 0)

    def test_scanner_rejects_outside_path(self):
        with self.assertRaises(Exception):
            ProjectScanner(self.workspace).scan("../")

    def test_language_detection(self):
        self.assertEqual(detect_language("main.py"), "Python")
        self.assertEqual(detect_language("app.ts"), "TypeScript")
        self.assertEqual(detect_language("file.unknown"), "Unknown")

    def test_language_statistics(self):
        result = analyze_languages([
            {"path": "a.py"},
            {"path": "b.py"},
            {"path": "c.js"},
        ])

        self.assertEqual(result["total_files"], 3)
        self.assertEqual(result["languages"][0]["name"], "Python")
        self.assertEqual(result["languages"][0]["files"], 2)

    def test_project_mapper(self):
        result = map_project({
            "root": ".",
            "files": [
                {"path": "src/main.py", "name": "main.py"},
                {"path": "src/utils.py", "name": "utils.py"},
            ],
            "total_files": 2,
            "skipped_files": 0,
            "truncated": False,
        })

        self.assertEqual(result["total_files"], 2)
        self.assertEqual(result["directories"][0]["path"], "src")

    def test_symbol_indexer(self):
        (self.root / "sample.py").write_text(
            "class Agent:\n"
            "    def run(self):\n"
            "        return True\n"
            "\n"
            "def helper():\n"
            "    pass\n"
        )

        result = SymbolIndexer(self.workspace).index_file(
            "sample.py"
        )

        names = [
            item["qualified_name"]
            for item in result["symbols"]
        ]

        self.assertIn("Agent", names)
        self.assertIn("Agent.run", names)
        self.assertIn("helper", names)
        self.assertEqual(result["total_symbols"], 3)

    def test_symbol_indexer_handles_invalid_python(self):
        (self.root / "broken.py").write_text(
            "def broken(:\n"
        )

        result = SymbolIndexer(self.workspace).index_file(
            "broken.py"
        )

        self.assertIsNotNone(result["error"])
        self.assertEqual(result["symbols"], [])

    def test_symbol_metadata_function(self):
        (self.root / "metadata.py").write_text(
            'def calculate(price: float, tax: float = 0.1) -> float:\n'
            '    """Calculate final price."""\n'
            '    return price + tax\n'
        )

        result = SymbolIndexer(self.workspace).index_file(
            "metadata.py"
        )

        symbol = result["symbols"][0]

        self.assertEqual(symbol["name"], "calculate")
        self.assertEqual(symbol["type"], "function")
        self.assertFalse(symbol["is_method"])
        self.assertEqual(symbol["return_annotation"], "float")
        self.assertEqual(
            symbol["docstring"],
            "Calculate final price.",
        )
        self.assertEqual(
            symbol["parameters"][0]["name"],
            "price",
        )
        self.assertEqual(
            symbol["parameters"][0]["annotation"],
            "float",
        )
        self.assertEqual(
            symbol["parameters"][1]["default"],
            "0.1",
        )

    def test_symbol_metadata_method(self):
        (self.root / "agent.py").write_text(
            "class Agent:\n"
            "    @staticmethod\n"
            "    def run(task: str) -> bool:\n"
            '        """Execute task."""\n'
            "        return True\n"
        )

        result = SymbolIndexer(self.workspace).index_file(
            "agent.py"
        )

        symbol = next(
            item for item in result["symbols"]
            if item["name"] == "run"
        )

        self.assertEqual(symbol["type"], "function")
        self.assertTrue(symbol["is_method"])
        self.assertEqual(symbol["parent_class"], "Agent")
        self.assertEqual(
            symbol["decorators"],
            ["staticmethod"],
        )
        self.assertEqual(
            symbol["docstring"],
            "Execute task.",
        )

    def test_symbol_metadata_async_function(self):
        (self.root / "async_agent.py").write_text(
            "async def execute(task: str) -> dict:\n"
            '    """Execute asynchronously."""\n'
            "    return {}\n"
        )

        result = SymbolIndexer(self.workspace).index_file(
            "async_agent.py"
        )

        symbol = result["symbols"][0]

        self.assertEqual(symbol["type"], "async_function")
        self.assertFalse(symbol["is_method"])
        self.assertEqual(
            symbol["return_annotation"],
            "dict",
        )

if __name__ == "__main__":
    unittest.main()
