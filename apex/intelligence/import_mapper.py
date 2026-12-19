import ast
import importlib.util
from pathlib import Path


MAX_FILE_SIZE = 512 * 1024


def _module_name(relative_path: Path) -> str:
    parts = list(relative_path.with_suffix("").parts)

    if parts and parts[-1] == "__init__":
        parts.pop()

    return ".".join(parts)


def _resolve_module(name: str, index: dict) -> str | None:
    if name in index:
        return index[name]

    return None


def map_imports(root: Path, max_file_size: int = MAX_FILE_SIZE) -> dict:
    root = Path(root).resolve()

    if not root.is_dir():
        raise ValueError("Project root must be a directory")

    index = {}
    python_files = []

    for path in root.rglob("*.py"):
        if path.is_symlink() or not path.is_file():
            continue

        try:
            relative = path.relative_to(root)
        except ValueError:
            continue

        if any(
            part in {
                ".git", ".venv", "venv", "__pycache__",
                "node_modules", "dist", "build", ".apex_backups"
            }
            for part in relative.parts
        ):
            continue

        if path.stat().st_size > max_file_size:
            continue

        module = _module_name(relative)

        if module:
            index[module] = relative.as_posix()
            python_files.append((path, relative, module))

    edges = []
    imports = []
    unresolved = []

    for path, relative, source_module in python_files:
        try:
            source = path.read_text(encoding="utf-8")
            tree = ast.parse(source, filename=str(relative))
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        for node in ast.walk(tree):
            candidates = []

            if isinstance(node, ast.Import):
                for alias in node.names:
                    candidates.append((alias.name, "import"))

            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    package = source_module.split(".")[:-1]

                    if path.name == "__init__.py":
                        package = source_module.split(".")

                    package_name = ".".join(package)

                    try:
                        base = importlib.util.resolve_name(
                            "." * node.level + (node.module or ""),
                            package_name
                        )
                    except (ImportError, ValueError):
                        base = None
                else:
                    base = node.module

                if base:
                    candidates.append((base, "from_import"))

                    for alias in node.names:
                        if alias.name != "*":
                            candidates.append(
                                (base + "." + alias.name, "from_import_member")
                            )

            for target, kind in candidates:
                resolved = _resolve_module(target, index)

                item = {
                    "source": relative.as_posix(),
                    "target_module": target,
                    "kind": kind,
                    "line": node.lineno,
                    "resolved_to": resolved,
                }

                imports.append(item)

                if resolved:
                    edges.append({
                        "source": relative.as_posix(),
                        "target": resolved,
                        "module": target,
                        "line": node.lineno,
                    })
                else:
                    unresolved.append(item)

    return {
        "total_python_files": len(python_files),
        "total_imports": len(imports),
        "total_internal_edges": len(edges),
        "modules": [
            {"name": name, "path": path}
            for name, path in sorted(index.items())
        ],
        "edges": edges,
        "imports": imports,
        "unresolved": unresolved,
    }
