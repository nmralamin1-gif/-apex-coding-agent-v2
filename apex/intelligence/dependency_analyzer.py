import json
import re
import tomllib
from pathlib import Path


def _requirements(path: Path) -> list:
    result = []

    for line in path.read_text(
        encoding="utf-8",
        errors="replace"
    ).splitlines():
        line = line.strip()

        if not line or line.startswith("#") or line.startswith("-"):
            continue

        match = re.match(
            r"^([A-Za-z0-9_.-]+)\s*(.*)$",
            line
        )
        if match:
            result.append({
                "name": match.group(1),
                "constraint": match.group(2).strip(),
                "source": path.name,
            })

    return result


def _package_json(path: Path) -> list:
    data = json.loads(path.read_text(encoding="utf-8"))
    result = []

    for section in ("dependencies", "devDependencies"):
        values = data.get(section, {})
        if not isinstance(values, dict):
            continue

        for name, version in values.items():
            result.append({
                "name": name,
                "constraint": str(version),
                "section": section,
                "source": path.name,
            })

    return result


def _pyproject(path: Path) -> list:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    result = []

    project = data.get("project", {})
    for item in project.get("dependencies", []):
        match = re.match(r"^([A-Za-z0-9_.-]+)(.*)$", item)
        if match:
            result.append({
                "name": match.group(1),
                "constraint": match.group(2).strip(),
                "source": path.name,
            })

    return result


def analyze_dependencies(root: Path) -> dict:
    root = Path(root).resolve()
    dependencies = []
    errors = []

    analyzers = {
        "requirements.txt": _requirements,
        "package.json": _package_json,
        "pyproject.toml": _pyproject,
    }

    for filename, analyzer in analyzers.items():
        path = root / filename

        if not path.is_file() or path.is_symlink():
            continue

        try:
            dependencies.extend(analyzer(path))
        except (OSError, ValueError, TypeError, KeyError) as exc:
            errors.append({
                "manifest": filename,
                "error": str(exc),
            })

    return {
        "total_dependencies": len(dependencies),
        "dependencies": dependencies,
        "errors": errors,
    }
