import hashlib
import tempfile
import unittest
from pathlib import Path

from apex.core.errors import ToolError
from apex.execution.factory import build_tool_registry
from apex.execution.file_editing_tools import _backup


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FileHardeningTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.registry, self.workspace = build_tool_registry(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def handler(self, name):
        return self.registry.get(name).handler

    def test_read_file_returns_sha256(self):
        target = self.root / "sample.txt"
        target.write_bytes(b"hello apex")

        result = self.handler("read_file")("sample.txt")

        self.assertEqual(result["sha256"], sha(b"hello apex"))
        self.assertEqual(result["size"], 10)

    def test_edit_rejects_binary_file(self):
        target = self.root / "binary.bin"
        target.write_bytes(b"\xff\xfe\x00\x01")

        with self.assertRaises(ToolError):
            self.handler("edit_file")(
                "binary.bin",
                "replacement",
                sha(target.read_bytes()),
            )

        self.assertEqual(target.read_bytes(), b"\xff\xfe\x00\x01")

    def test_backup_symlink_is_rejected(self):
        target = self.root / "sample.txt"
        target.write_text("original")

        outside = Path(self.temp.name).parent / (
            "apex-outside-" + next(tempfile._get_candidate_names())
        )
        outside.mkdir()

        backup_dir = target.parent / ".apex_backups"

        try:
            backup_dir.symlink_to(outside, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest("Symlink creation unavailable on this filesystem")

        try:
            with self.assertRaises(ToolError):
                self.handler("edit_file")(
                    "sample.txt",
                    "changed",
                    sha(b"original"),
                )

            self.assertEqual(target.read_text(), "original")
            self.assertEqual(list(outside.iterdir()), [])
        finally:
            backup_dir.unlink(missing_ok=True)
            outside.rmdir()


    def test_backup_retention_keeps_latest_twenty(self):
        target = self.root / "sample.txt"
        target.write_text("original")
        backup_dir = self.root / ".apex_backups"
        backup_dir.mkdir()
        for index in range(25):
            (backup_dir / f"old-{index}.bak").write_text(str(index))
        _backup(target, self.workspace)
        backups = list(backup_dir.glob("*.bak"))
        self.assertEqual(len(backups), 20)
        self.assertTrue(any(item.name.startswith("sample.txt.") for item in backups))

    def test_write_never_overwrites_existing_file(self):
        target = self.root / "existing.txt"
        target.write_text("original")

        with self.assertRaises(ToolError):
            self.handler("write_file")(
                "existing.txt",
                "replacement",
            )

        self.assertEqual(target.read_text(), "original")


if __name__ == "__main__":
    unittest.main()
