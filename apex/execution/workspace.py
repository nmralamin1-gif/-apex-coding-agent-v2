from pathlib import Path

from apex.core.config import settings
from apex.core.errors import WorkspaceViolation


class WorkspaceManager:

    def __init__(self, root=None):
        self.root = Path(
            root or settings.workspace_dir
        ).resolve()

        self.root.mkdir(parents=True, exist_ok=True)

    def resolve(self, relative_path=".", must_exist=False):
        if not isinstance(relative_path, str):
            raise WorkspaceViolation("Path must be a string")

        if "\x00" in relative_path:
            raise WorkspaceViolation("Invalid path")

        candidate = Path(relative_path)

        if candidate.is_absolute():
            raise WorkspaceViolation(
                "Absolute paths are not allowed"
            )

        try:
            resolved = (self.root / candidate).resolve(
                strict=must_exist
            )
            resolved.relative_to(self.root)
        except (ValueError, OSError, RuntimeError) as exc:
            raise WorkspaceViolation(
                "Path is outside workspace or invalid"
            ) from exc

        return resolved

    def relative(self, path):
        try:
            return str(Path(path).relative_to(self.root))
        except ValueError as exc:
            raise WorkspaceViolation(
                "Path is outside workspace"
            ) from exc
