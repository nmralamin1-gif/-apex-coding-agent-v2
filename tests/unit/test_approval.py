import unittest
import uuid

from apex.core.errors import (
    ApprovalRequired,
    ToolValidationError,
)
from apex.execution.approval import ApprovalManager
from apex.execution.registry import (
    ToolDefinition,
    ToolRegistry,
)
from apex.memory.task_repository import TaskRepository
from apex.memory.database import get_connection


class ApprovalTests(unittest.IsolatedAsyncioTestCase):

    def setUp(self):
        self.task_repo = TaskRepository()

        task = self.task_repo.create(
            title=f"[TEST] Approval {uuid.uuid4()}",
            description="Temporary approval test task",
        )
        self.task_id = task["id"]

        self.manager = ApprovalManager()
        self.registry = ToolRegistry(self.manager)
        self.executed = []

        self.registry.register(
            ToolDefinition(
                name="write_test",
                description="Test write permission",
                parameters={
                    "type": "object",
                    "properties": {
                        "content": {"type": "string"},
                    },
                    "required": ["content"],
                    "additionalProperties": False,
                },
                handler=lambda content: self.executed.append(content),
                permission="write",
            )
        )

    def tearDown(self):
        db = get_connection()
        try:
            db.execute(
                "DELETE FROM approval_requests WHERE task_id = ?",
                (self.task_id,),
            )
            db.execute(
                "DELETE FROM task_events WHERE task_id = ?",
                (self.task_id,),
            )
            db.execute(
                "DELETE FROM tasks WHERE id = ?",
                (self.task_id,),
            )
            db.commit()
        finally:
            db.close()

    async def test_write_requires_approval(self):
        with self.assertRaises(ApprovalRequired) as context:
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                task_id=self.task_id,
            )

        self.assertTrue(context.exception.request_id)
        self.assertEqual(self.executed, [])

        pending = self.manager.pending(self.task_id)
        self.assertEqual(len(pending), 1)

    async def test_approved_write_executes(self):
        with self.assertRaises(ApprovalRequired) as context:
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                task_id=self.task_id,
            )

        request_id = context.exception.request_id
        self.manager.approve(request_id)

        result = await self.registry.execute(
            "write_test",
            {"content": "hello"},
            approval_id=request_id,
            task_id=self.task_id,
        )

        self.assertTrue(result["ok"])
        self.assertEqual(self.executed, ["hello"])

    async def test_approval_cannot_be_reused(self):
        with self.assertRaises(ApprovalRequired) as context:
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                task_id=self.task_id,
            )

        request_id = context.exception.request_id
        self.manager.approve(request_id)

        await self.registry.execute(
            "write_test",
            {"content": "hello"},
            approval_id=request_id,
            task_id=self.task_id,
        )

        with self.assertRaises(ApprovalRequired):
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                approval_id=request_id,
                task_id=self.task_id,
            )

    async def test_approval_bound_to_arguments(self):
        with self.assertRaises(ApprovalRequired) as context:
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                task_id=self.task_id,
            )

        request_id = context.exception.request_id
        self.manager.approve(request_id)

        with self.assertRaises(ApprovalRequired):
            await self.registry.execute(
                "write_test",
                {"content": "different"},
                approval_id=request_id,
                task_id=self.task_id,
            )

        self.assertEqual(self.executed, [])

    async def test_approval_bound_to_task(self):
        with self.assertRaises(ApprovalRequired) as context:
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
                task_id=self.task_id,
            )

        request_id = context.exception.request_id
        self.manager.approve(request_id)

        other_task = self.task_repo.create(
            title=f"[TEST] Other task {uuid.uuid4()}",
            description="Task isolation test",
        )

        try:
            with self.assertRaises(ApprovalRequired):
                await self.registry.execute(
                    "write_test",
                    {"content": "hello"},
                    approval_id=request_id,
                    task_id=other_task["id"],
                )

            self.assertEqual(self.executed, [])
        finally:
            db = get_connection()
            try:
                db.execute(
                    "DELETE FROM approval_requests WHERE task_id = ?",
                    (other_task["id"],),
                )
                db.execute(
                    "DELETE FROM task_events WHERE task_id = ?",
                    (other_task["id"],),
                )
                db.execute(
                    "DELETE FROM tasks WHERE id = ?",
                    (other_task["id"],),
                )
                db.commit()
            finally:
                db.close()

    async def test_missing_task_id_rejected(self):
        with self.assertRaises(ToolValidationError):
            await self.registry.execute(
                "write_test",
                {"content": "hello"},
            )

        self.assertEqual(self.executed, [])

    async def test_read_does_not_require_approval(self):
        registry = ToolRegistry()

        registry.register(
            ToolDefinition(
                name="read_test",
                description="Read test",
                parameters={
                    "type": "object",
                    "properties": {},
                    "required": [],
                    "additionalProperties": False,
                },
                handler=lambda: "ok",
                permission="read",
            )
        )

        result = await registry.execute("read_test", {})
        self.assertTrue(result["ok"])

    async def test_unknown_permission_rejected(self):
        with self.assertRaises(ToolValidationError):
            self.registry.register(
                ToolDefinition(
                    name="bad_tool",
                    description="Bad permission",
                    parameters={"type": "object"},
                    handler=lambda: None,
                    permission="admin",
                )
            )

    async def test_numeric_bounds(self):
        registry = ToolRegistry()

        registry.register(
            ToolDefinition(
                name="bounded",
                description="Bounded input",
                parameters={
                    "type": "object",
                    "properties": {
                        "count": {
                            "type": "integer",
                            "minimum": 1,
                            "maximum": 5,
                        }
                    },
                    "required": ["count"],
                    "additionalProperties": False,
                },
                handler=lambda count: count,
            )
        )

        with self.assertRaises(ToolValidationError):
            await registry.execute("bounded", {"count": 10})


if __name__ == "__main__":
    unittest.main()
