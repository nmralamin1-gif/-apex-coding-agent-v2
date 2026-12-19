import tempfile
import unittest
from pathlib import Path

from apex.intelligence.import_mapper import map_imports


class ImportMapperTests(unittest.TestCase):

    def test_maps_internal_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            (root / "main.py").write_text(
                "import helpers\n"
                "from services import api\n"
            )

            (root / "helpers.py").write_text("VALUE = 1\n")

            services = root / "services"
            services.mkdir()
            (services / "__init__.py").write_text("")
            (services / "api.py").write_text("def run(): pass\n")

            result = map_imports(root)

            self.assertGreaterEqual(
                result["total_internal_edges"], 2
            )

    def test_maps_relative_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            package = root / "app"
            package.mkdir()

            (package / "__init__.py").write_text("")
            (package / "helpers.py").write_text("VALUE = 1\n")
            (package / "main.py").write_text(
                "from . import helpers\n"
            )

            result = map_imports(root)

            self.assertTrue(any(
                edge["target"] == "app/helpers.py"
                for edge in result["edges"]
            ))

    def test_external_import_is_unresolved(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "main.py").write_text("import requests\n")

            result = map_imports(root)

            self.assertEqual(
                result["total_internal_edges"], 0
            )
            self.assertTrue(result["unresolved"])

    def test_ignores_virtual_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            venv = root / ".venv"
            venv.mkdir()
            (venv / "package.py").write_text("VALUE = 1\n")

            (root / "main.py").write_text("import package\n")

            result = map_imports(root)

            self.assertEqual(result["total_python_files"], 1)
            self.assertEqual(result["total_internal_edges"], 0)

    def test_invalid_python_is_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "broken.py").write_text("def broken(:\n")

            result = map_imports(root)

            self.assertEqual(result["total_python_files"], 1)
            self.assertEqual(result["total_imports"], 0)


if __name__ == "__main__":
    unittest.main()
