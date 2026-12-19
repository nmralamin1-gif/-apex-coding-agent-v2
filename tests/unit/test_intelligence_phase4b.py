import json
import tempfile
import unittest
from pathlib import Path

from apex.intelligence.framework_detector import detect_frameworks
from apex.intelligence.dependency_analyzer import analyze_dependencies


class FrameworkDetectorTests(unittest.TestCase):
    def test_detect_fastapi(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text(
                "fastapi>=0.100\nuvicorn\n"
            )

            result = detect_frameworks(root)

            self.assertIn("FastAPI", result["frameworks"])

    def test_no_framework_without_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = detect_frameworks(Path(tmp))
            self.assertEqual(result["frameworks"], [])

    def test_reject_symlink_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "outside.txt"
            outside.write_text("fastapi")
            (root / "requirements.txt").symlink_to(outside)

            result = detect_frameworks(root)
            self.assertEqual(result["frameworks"], [])


class DependencyAnalyzerTests(unittest.TestCase):
    def test_requirements(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "requirements.txt").write_text(
                "fastapi>=0.100\nhttpx==0.27\n"
            )

            result = analyze_dependencies(root)

            self.assertEqual(result["total_dependencies"], 2)
            self.assertEqual(
                result["dependencies"][0]["name"],
                "fastapi"
            )

    def test_package_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text(json.dumps({
                "dependencies": {"react": "^19.0.0"},
                "devDependencies": {"vite": "^6.0.0"}
            }))

            result = analyze_dependencies(root)

            self.assertEqual(result["total_dependencies"], 2)

    def test_pyproject(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "pyproject.toml").write_text(
                '[project]\nname = "demo"\n'
                'dependencies = ["fastapi>=0.100", "httpx"]\n'
            )

            result = analyze_dependencies(root)

            self.assertEqual(result["total_dependencies"], 2)

    def test_invalid_manifest_reports_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "package.json").write_text("{invalid")

            result = analyze_dependencies(root)

            self.assertEqual(result["total_dependencies"], 0)
            self.assertEqual(len(result["errors"]), 1)


if __name__ == "__main__":
    unittest.main()
