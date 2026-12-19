import tempfile
import unittest

from pathlib import Path

from apex.core.errors import (
    ToolValidationError,
    ToolNotFoundError,
    WorkspaceViolation,
)
from apex.execution.registry import (
    ToolDefinition,
    ToolRegistry,
)
from apex.execution.workspace import WorkspaceManager
from apex.execution.factory import build_tool_registry


class ToolRegistryTests(unittest.IsolatedAsyncioTestCase):

    async def asyncSetUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)

        (self.root / "sample.py").write_text(
            "def initialize_database():\n    return True\n",
            encoding="utf-8",
        )

        self.registry, self.workspace = build_tool_registry(
            self.root
        )

    async def asyncTearDown(self):
        self.temp.cleanup()

    async def test_registered_tools(self):
        self.assertEqual(
            set(self.registry.names()),
            {
                "list_files",
                "read_file",
                "search_files",
                "write_file",
                "edit_file",
                "apply_patch",
                "delete_file",
            },
        )

    async def test_read_file(self):
        result = await self.registry.execute(
            "read_file",
            {"path": "sample.py"},
        )

        self.assertTrue(result["ok"])
        self.assertIn(
            "initialize_database",
            result["result"]["content"],
        )

    async def test_list_files(self):
        result = await self.registry.execute(
            "list_files",
            {"path": "."},
        )

        self.assertGreater(result["result"]["count"], 0)

    async def test_search_files(self):
        result = await self.registry.execute(
            "search_files",
            {"query": "initialize_database"},
        )

        self.assertEqual(result["result"]["count"], 1)

    async def test_unknown_tool(self):
        with self.assertRaises(ToolNotFoundError):
            await self.registry.execute(
                "delete_everything",
                {},
            )

    async def test_missing_argument(self):
        with self.assertRaises(ToolValidationError):
            await self.registry.execute(
                "read_file",
                {},
            )

    async def test_unknown_argument(self):
        with self.assertRaises(ToolValidationError):
            await self.registry.execute(
                "read_file",
                {
                    "path": "sample.py",
                    "extra": True,
                },
            )

    async def test_path_traversal(self):
        with self.assertRaises(WorkspaceViolation):
            self.workspace.resolve("../outside.txt")

    async def test_read_outside_workspace(self):
        with self.assertRaises(WorkspaceViolation):
            await self.registry.execute(
                "read_file",
                {"path": "../outside.txt"},
            )

    async def test_invalid_regex(self):
        with self.assertRaises(Exception):
            await self.registry.execute(
                "search_files",
                {"query": "["},
            )


    async def test_sync_handler_does_not_block_event_loop(self):
        import asyncio
        import time

        registry = ToolRegistry()
        registry.register(ToolDefinition(
            name="slow_sync", description="slow", parameters={"type": "object", "properties": {}},
            handler=lambda: time.sleep(0.08) or "done",
        ))
        started = time.monotonic()
        task = asyncio.create_task(registry.execute("slow_sync", {}))
        await asyncio.sleep(0.01)
        elapsed = time.monotonic() - started
        result = await task
        self.assertLess(elapsed, 0.06)
        self.assertEqual(result["result"], "done")

    async def test_duplicate_tool(self):
        registry = ToolRegistry()

        definition = ToolDefinition(
            name="test_tool",
            description="Test",
            parameters={
                "type": "object",
                "properties": {},
            },
            handler=lambda: "ok",
        )

        registry.register(definition)

        with self.assertRaises(ToolValidationError):
            registry.register(definition)


if __name__ == "__main__":
    unittest.main()
