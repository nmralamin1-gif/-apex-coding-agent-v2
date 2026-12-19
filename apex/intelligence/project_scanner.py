from pathlib import Path

from apex.execution.workspace import WorkspaceManager


IGNORED_DIRS = {
    ".git", ".venv", "venv", "__pycache__",
    ".pytest_cache", ".mypy_cache", ".ruff_cache",
    "node_modules", "dist", "build", ".idea",
    ".vscode", ".next", ".expo", "coverage", ".apex_backups",
}

IGNORED_FILES = {
    ".DS_Store",
}

DEFAULT_EXTENSIONS = {
    ".py", ".js", ".jsx", ".ts", ".tsx",
    ".java", ".kt", ".kts", ".go", ".rs",
    ".c", ".h", ".cpp", ".hpp",
    ".cs", ".php", ".rb", ".swift",
    ".dart", ".lua", ".sh", ".sql",
    ".html", ".css", ".scss", ".json",
    ".yaml", ".yml", ".toml", ".xml",
    ".md", ".txt",
}


class ProjectScanner:
    def __init__(
        self,
        workspace=None,
        max_files=10000,
        max_file_size=1024 * 1024,
        extensions=None,
    ):
        self.workspace = workspace or WorkspaceManager()
        self.max_files = max(1, int(max_files))
        self.max_file_size = max(1, int(max_file_size))
        self.extensions = extensions or DEFAULT_EXTENSIONS

    def scan(self, relative_path="."):
        root = self.workspace.resolve(
            relative_path,
            must_exist=True,
        )

        if not root.is_dir():
            raise ValueError("Scan target must be a directory")

        results = []
        skipped = 0
        truncated = False

        for current, dirs, files in __import__("os").walk(
            root,
            followlinks=False,
        ):
            current_path = Path(current)

            dirs[:] = sorted(
                name for name in dirs
                if name not in IGNORED_DIRS
                and not (current_path / name).is_symlink()
            )

            for filename in sorted(files):
                path = current_path / filename

                if filename in IGNORED_FILES:
                    skipped += 1
                    continue

                if path.is_symlink():
                    skipped += 1
                    continue

                if path.suffix.lower() not in self.extensions:
                    skipped += 1
                    continue

                try:
                    resolved = path.resolve(strict=True)
                    resolved.relative_to(self.workspace.root)

                    if not resolved.is_file():
                        skipped += 1
                        continue

                    size = resolved.stat().st_size

                    if size > self.max_file_size:
                        skipped += 1
                        continue

                    relative = self.workspace.relative(resolved)

                    results.append({
                        "path": relative,
                        "name": resolved.name,
                        "extension": resolved.suffix.lower(),
                        "size": size,
                    })

                except (OSError, ValueError, RuntimeError):
                    skipped += 1
                    continue

                if len(results) >= self.max_files:
                    truncated = True
                    break

            if truncated:
                break

        return {
            "root": self.workspace.relative(root),
            "files": results,
            "total_files": len(results),
            "skipped_files": skipped,
            "truncated": truncated,
        }
