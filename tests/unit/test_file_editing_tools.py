import hashlib
import tempfile
import unittest
from pathlib import Path

from apex.execution.factory import build_tool_registry
from apex.core.errors import ToolError, ApprovalRequired


def sha(data):
    return hashlib.sha256(data).hexdigest()


class FileEditingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.registry, self.workspace = build_tool_registry(self.root)

    def tearDown(self):
        self.temp.cleanup()

    def handler(self, name):
        return self.registry.get(name).handler

    def test_write_new_file(self):
        result = self.handler("write_file")(
            "hello.txt", "Hello Apex"
        )
        self.assertEqual(
            (self.root / "hello.txt").read_text(),
            "Hello Apex",
        )
        self.assertEqual(result["action"], "created")

    def test_write_does_not_overwrite(self):
        (self.root / "hello.txt").write_text("original")
        with self.assertRaises(ToolError):
            self.handler("write_file")("hello.txt", "changed")

    def test_edit_with_correct_hash(self):
        target = self.root / "hello.txt"
        target.write_text("old")
        result = self.handler("edit_file")(
            "hello.txt", "new", sha(b"old")
        )
        self.assertEqual(target.read_text(), "new")
        self.assertTrue((self.root / result["backup"]).is_file())

    def test_edit_rejects_stale_hash(self):
        target = self.root / "hello.txt"
        target.write_text("changed")
        with self.assertRaises(ToolError):
            self.handler("edit_file")(
                "hello.txt", "new", sha(b"old")
            )
        self.assertEqual(target.read_text(), "changed")

    def test_patch_exact_match(self):
        target = self.root / "hello.txt"
        target.write_text("alpha beta")
        self.handler("apply_patch")(
            "hello.txt", "alpha", "gamma", sha(b"alpha beta")
        )
        self.assertEqual(target.read_text(), "gamma beta")

    def test_patch_rejects_multiple_matches(self):
        target = self.root / "hello.txt"
        target.write_text("alpha alpha")
        with self.assertRaises(ToolError):
            self.handler("apply_patch")(
                "hello.txt", "alpha", "beta", sha(b"alpha alpha")
            )

    def test_delete_creates_backup(self):
        target = self.root / "hello.txt"
        target.write_text("remove me")
        result = self.handler("delete_file")(
            "hello.txt", sha(b"remove me")
        )
        self.assertFalse(target.exists())
        self.assertTrue((self.root / result["backup"]).is_file())

    def test_path_traversal_rejected(self):
        with self.assertRaises(Exception):
            self.handler("write_file")("../outside.txt", "bad")

    def test_write_tools_require_approval(self):
        self.assertEqual(
            self.registry.get("write_file").permission, "write"
        )
        with self.assertRaises(ApprovalRequired):
            import asyncio
            asyncio.run(
                self.registry.execute(
                    "write_file",
                    {"path": "test.txt", "content": "test"},
                    task_id="test-task",
                    tool_call_id="call-test",
                )
            )


if __name__ == "__main__":
    unittest.main()
