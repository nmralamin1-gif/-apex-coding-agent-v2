import hashlib
import re

from pathlib import Path

from apex.core.errors import (
    ToolError,
    WorkspaceViolation,
)
from apex.execution.workspace import WorkspaceManager
from apex.execution.registry import (
    ToolDefinition,
    ToolRegistry,
)


MAX_FILE_BYTES = 512 * 1024
MAX_RESULTS = 100
MAX_SEARCH_FILES = 3000

IGNORED_DIRS = {
    ".git",
    ".venv",
    "__pycache__",
    "node_modules",
    "dist",
    "build",
    ".apex_backups",
}


def create_filesystem_tools(
    registry: ToolRegistry,
    workspace: WorkspaceManager,
):
    def list_files(path=".", max_depth=3):
        if not 0 <= max_depth <= 10:
            raise ToolError("max_depth must be between 0 and 10")

        root = workspace.resolve(path, must_exist=True)

        if not root.is_dir():
            raise ToolError("Target is not a directory")

        results = []

        def walk(directory, depth):
            if depth > max_depth or len(results) >= MAX_RESULTS:
                return

            try:
                entries = sorted(
                    directory.iterdir(),
                    key=lambda item: item.name.lower(),
                )
            except OSError:
                return

            for entry in entries:
                if len(results) >= MAX_RESULTS:
                    break

                if entry.name in IGNORED_DIRS:
                    continue

                if entry.is_symlink():
                    continue

                results.append({
                    "path": workspace.relative(entry),
                    "type": (
                        "directory" if entry.is_dir() else "file"
                    ),
                })

                if entry.is_dir() and depth < max_depth:
                    walk(entry, depth + 1)

        walk(root, 0)

        return {
            "files": results,
            "count": len(results),
            "truncated": len(results) >= MAX_RESULTS,
        }

    def read_file(path):
        target = workspace.resolve(path, must_exist=True)

        if not target.is_file():
            raise ToolError("Target is not a file")

        if target.stat().st_size > MAX_FILE_BYTES:
            raise ToolError("File exceeds read size limit")

        try:
            raw = target.read_bytes()
            content = raw.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("File is not valid UTF-8 text") from exc

        return {
            "path": workspace.relative(target),
            "content": content,
            "size": len(raw),
            "sha256": hashlib.sha256(raw).hexdigest(),
        }

    def search_files(query, path=".", max_results=50):
        if not query:
            raise ToolError("Search query cannot be empty")

        if not 1 <= max_results <= MAX_RESULTS:
            raise ToolError("Invalid max_results")

        try:
            pattern = re.compile(query)
        except re.error as exc:
            raise ToolError("Invalid regular expression") from exc

        root = workspace.resolve(path, must_exist=True)

        if not root.is_dir():
            raise ToolError("Search target is not a directory")

        results = []
        scanned = 0
        truncated = False

        for file_path in root.rglob("*"):
            if scanned >= MAX_SEARCH_FILES:
                truncated = True
                break

            if not file_path.is_file() or file_path.is_symlink():
                continue

            try:
                relative = file_path.relative_to(root)

                if any(
                    part in IGNORED_DIRS
                    for part in relative.parts
                ):
                    continue

                safe_path = workspace.resolve(
                    str(file_path.relative_to(workspace.root)),
                    must_exist=True,
                )

                if safe_path != file_path.resolve():
                    continue

                if file_path.stat().st_size > MAX_FILE_BYTES:
                    continue

                scanned += 1

                with file_path.open(
                    "r",
                    encoding="utf-8",
                ) as handle:
                    for line_number, line in enumerate(handle, 1):
                        if pattern.search(line):
                            results.append({
                                "path": workspace.relative(file_path),
                                "line": line_number,
                                "text": line.rstrip()[:500],
                            })

                            if len(results) >= max_results:
                                truncated = True
                                break

                if len(results) >= max_results:
                    break

            except (OSError, UnicodeDecodeError, ValueError):
                continue

        return {
            "matches": results,
            "count": len(results),
            "files_scanned": scanned,
            "truncated": truncated,
        }

    registry.register(ToolDefinition(
        name="list_files",
        description="List files and directories in the project workspace.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "max_depth": {
                    "type": "integer",
                    "minimum": 0,
                    "maximum": 10,
                },
            },
            "additionalProperties": False,
        },
        handler=list_files,
        permission="read",
    ))

    registry.register(ToolDefinition(
        name="read_file",
        description="Read a UTF-8 text file inside the project workspace.",
        parameters={
            "type": "object",
            "properties": {
                "path": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 1024,
                },
            },
            "required": ["path"],
            "additionalProperties": False,
        },
        handler=read_file,
        permission="read",
    ))

    registry.register(ToolDefinition(
        name="search_files",
        description="Search text using a regular expression inside project files.",
        parameters={
            "type": "object",
            "properties": {
                "query": {
                    "type": "string",
                    "minLength": 1,
                    "maxLength": 500,
                },
                "path": {"type": "string"},
                "max_results": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 100,
                },
            },
            "required": ["query"],
            "additionalProperties": False,
        },
        handler=search_files,
        permission="read",
    ))

    return registry
