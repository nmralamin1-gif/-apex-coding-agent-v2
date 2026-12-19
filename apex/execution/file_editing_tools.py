import hashlib
import os
import re
import shutil
import tempfile
import time
import uuid
from pathlib import Path

from apex.core.errors import ToolError, WorkspaceViolation
from apex.execution.registry import ToolDefinition, ToolRegistry
from apex.execution.workspace import WorkspaceManager


MAX_FILE_BYTES = 512 * 1024
HASH_PATTERN = re.compile(r"^[a-f0-9]{64}$")


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _check_hash(value):
    if not isinstance(value, str) or not HASH_PATTERN.fullmatch(value):
        raise ToolError("A valid expected_sha256 is required")


def _read_bytes(path: Path) -> bytes:
    if not path.is_file():
        raise ToolError("Target is not a regular file")

    if path.stat().st_size > MAX_FILE_BYTES:
        raise ToolError("File exceeds size limit")

    try:
        return path.read_bytes()
    except OSError as exc:
        raise ToolError("Unable to read target file") from exc


def _backup(path: Path, workspace: WorkspaceManager) -> str:
    backup_dir = path.parent / ".apex_backups"

    try:
        if backup_dir.is_symlink():
            raise ToolError("Backup directory cannot be a symlink")

        backup_dir.mkdir(mode=0o700, exist_ok=True)

        if backup_dir.is_symlink() or not backup_dir.is_dir():
            raise ToolError("Invalid backup directory")

        resolved = backup_dir.resolve(strict=True)
        resolved.relative_to(workspace.root)

        source = _read_bytes(path)
        destination = resolved / (
            f"{path.name}.{uuid.uuid4().hex}.bak"
        )

        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW

        fd = os.open(destination, flags, 0o600)
        with os.fdopen(fd, "wb") as handle:
            handle.write(source)
            handle.flush()
            os.fsync(handle.fileno())

        backups = sorted(
            (item for item in resolved.iterdir()
             if item.name.endswith(".bak") and item.is_file() and not item.is_symlink()),
            key=lambda item: item.stat().st_mtime,
            reverse=True,
        )
        cutoff = time.time() - (30 * 24 * 60 * 60)
        for index, item in enumerate(backups):
            try:
                if index >= 20 or item.stat().st_mtime < cutoff:
                    item.unlink(missing_ok=True)
            except OSError:
                pass

    except ToolError:
        raise
    except (OSError, ValueError) as exc:
        raise ToolError("Unable to create safe backup") from exc

    return str(destination)


def _atomic_create(path: Path, data: bytes):
    if len(data) > MAX_FILE_BYTES:
        raise ToolError("File exceeds size limit")

    if not path.parent.is_dir():
        raise ToolError("Parent directory does not exist")

    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW

    fd = None
    created = False

    try:
        fd = os.open(path, flags, 0o600)
        created = True

        with os.fdopen(fd, "wb") as handle:
            fd = None
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

    except FileExistsError as exc:
        raise ToolError("File already exists; use edit_file") from exc
    except OSError as exc:
        raise ToolError("Exclusive file creation failed") from exc
    finally:
        if fd is not None:
            os.close(fd)

        if created:
            try:
                if path.exists() and path.stat().st_size != len(data):
                    path.unlink()
            except OSError:
                pass


def _atomic_write(path: Path, data: bytes):
    if len(data) > MAX_FILE_BYTES:
        raise ToolError("File exceeds size limit")

    if not path.parent.is_dir():
        raise ToolError("Parent directory does not exist")

    temp_path = None

    try:
        fd, temp_name = tempfile.mkstemp(
            prefix=".apex-tmp-",
            dir=str(path.parent),
        )
        temp_path = Path(temp_name)

        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())

        os.replace(temp_path, path)

    except OSError as exc:
        raise ToolError("Atomic file write failed") from exc

    finally:
        if temp_path is not None:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass


def create_file_editing_tools(
    registry: ToolRegistry,
    workspace: WorkspaceManager,
):
    def write_file(path, content):
        if not isinstance(content, str):
            raise ToolError("Content must be text")

        target = workspace.resolve(path)

        if target.parent.resolve() != target.parent:
            raise WorkspaceViolation("Invalid parent directory")

        data = content.encode("utf-8")
        _atomic_create(target, data)

        return {
            "path": workspace.relative(target),
            "action": "created",
            "size": len(data),
            "sha256": _hash(data),
        }

    def edit_file(path, content, expected_sha256):
        _check_hash(expected_sha256)

        if not isinstance(content, str):
            raise ToolError("Content must be text")

        target = workspace.resolve(path, must_exist=True)
        original = _read_bytes(target)

        if _hash(original) != expected_sha256:
            raise ToolError("File changed; hash mismatch")

        try:
            original.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("Target is not UTF-8 text") from exc

        replacement = content.encode("utf-8")

        backup = _backup(target, workspace)
        _atomic_write(target, replacement)

        return {
            "path": workspace.relative(target),
            "action": "edited",
            "backup": workspace.relative(backup),
            "old_sha256": expected_sha256,
            "new_sha256": _hash(replacement),
            "size": len(replacement),
        }

    def apply_patch(
        path,
        old_text,
        new_text,
        expected_sha256,
    ):
        _check_hash(expected_sha256)

        if not isinstance(old_text, str) or not old_text:
            raise ToolError("old_text must not be empty")

        if not isinstance(new_text, str):
            raise ToolError("new_text must be text")

        target = workspace.resolve(path, must_exist=True)
        original = _read_bytes(target)

        if _hash(original) != expected_sha256:
            raise ToolError("File changed; hash mismatch")

        try:
            text = original.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ToolError("Target is not UTF-8 text") from exc

        occurrences = text.count(old_text)

        if occurrences != 1:
            raise ToolError(
                f"Patch requires exactly one match; found {occurrences}"
            )

        replacement = text.replace(old_text, new_text, 1)
        data = replacement.encode("utf-8")

        backup = _backup(target, workspace)
        _atomic_write(target, data)

        return {
            "path": workspace.relative(target),
            "action": "patched",
            "backup": workspace.relative(backup),
            "matches": 1,
            "old_sha256": expected_sha256,
            "new_sha256": _hash(data),
        }

    def delete_file(path, expected_sha256):
        _check_hash(expected_sha256)

        target = workspace.resolve(path, must_exist=True)
        original = _read_bytes(target)

        if _hash(original) != expected_sha256:
            raise ToolError("File changed; hash mismatch")

        backup = _backup(target, workspace)
        target.unlink()

        return {
            "path": workspace.relative(target),
            "action": "deleted",
            "backup": workspace.relative(backup),
            "sha256": expected_sha256,
        }

    registry.register(ToolDefinition(
        name="write_file",
        description="Create a new UTF-8 text file inside the workspace. Never overwrites existing files.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 1024},
                "content": {"type": "string", "maxLength": MAX_FILE_BYTES},
            },
            "required": ["path", "content"],
            "additionalProperties": False,
        },
        handler=write_file,
        permission="write",
    ))

    registry.register(ToolDefinition(
        name="edit_file",
        description="Replace an existing UTF-8 file after verifying its expected SHA-256 hash. Creates a backup.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 1024},
                "content": {"type": "string", "maxLength": MAX_FILE_BYTES},
                "expected_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
            },
            "required": ["path", "content", "expected_sha256"],
            "additionalProperties": False,
        },
        handler=edit_file,
        permission="write",
    ))

    registry.register(ToolDefinition(
        name="apply_patch",
        description="Replace exactly one occurrence of old_text in a UTF-8 file after SHA-256 verification. Creates a backup.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 1024},
                "old_text": {"type": "string", "minLength": 1, "maxLength": 20000},
                "new_text": {"type": "string", "maxLength": 20000},
                "expected_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
            },
            "required": ["path", "old_text", "new_text", "expected_sha256"],
            "additionalProperties": False,
        },
        handler=apply_patch,
        permission="write",
    ))

    registry.register(ToolDefinition(
        name="delete_file",
        description="Delete a file inside the workspace after SHA-256 verification. Creates a backup.",
        parameters={
            "type": "object",
            "properties": {
                "path": {"type": "string", "minLength": 1, "maxLength": 1024},
                "expected_sha256": {"type": "string", "minLength": 64, "maxLength": 64},
            },
            "required": ["path", "expected_sha256"],
            "additionalProperties": False,
        },
        handler=delete_file,
        permission="write",
    ))
