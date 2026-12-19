import unittest
import uuid

from apex.core.errors import ApprovalRequired
from apex.execution.approval import ApprovalManager
from apex.execution.registry import ToolDefinition, ToolRegistry
from apex.memory.approval_repository import ApprovalRepository
from apex.memory.database import get_connection, initialize_database
from apex.memory.task_repository import TaskRepository
from apex.memory.tool_execution_repository import ToolExecutionRepository


class RegistryJournalTests(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    async def asyncSetUp(self):
        self.tasks = TaskRepository()
        self.approvals = ApprovalManager(ApprovalRepository())
        self.journal = ToolExecutionRepository()

        task = self.tasks.create(
            title=f"[TEST] Registry Journal {uuid.uuid4()}"
        )
        self.task_id = task["id"]

        self.counter = {"calls": 0}

        def write_handler(path):
            self.counter["calls"] += 1
            return {"written": path}

        self.registry = ToolRegistry(
            approval_manager=self.approvals,
            execution_repository=self.journal,
        )

        self.registry.register(
            ToolDefinition(
                name="test_write",
                description="Test write handler",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string"}
                    },
                    "required": ["path"],
                    "additionalProperties": False,
                },
                handler=write_handler,
                permission="write",
            )
        )

    async def asyncTearDown(self):
        db = get_connection()
        try:
            for table in (
                "tool_executions",
                "approval_requests",
                "agent_sessions",
                "task_events",
            ):
                db.execute(
                    f"DELETE FROM {table} WHERE task_id = ?",
                    (self.task_id,),
                )

            db.execute(
                "DELETE FROM tasks WHERE id = ?",
                (self.task_id,),
            )
            db.commit()
        finally:
            db.close()

    async def test_approval_journal_and_replay(self):
        arguments = {"path": "example.txt"}

        # First call must pause for approval.
        with self.assertRaises(ApprovalRequired) as caught:
            await self.registry.execute(
                "test_write",
                arguments,
                task_id=self.task_id,
                tool_call_id="call_1",
            )

        approval_id = caught.exception.request_id

        execution = self.journal.get_by_call(
            self.task_id,
            "call_1",
        )

        self.assertEqual(execution["status"], "pending")
        self.assertEqual(execution["approval_id"], approval_id)
        self.assertEqual(self.counter["calls"], 0)

        # Approve and execute.
        self.approvals.approve(approval_id)

        result = await self.registry.execute(
            "test_write",
            arguments,
            approval_id=approval_id,
            task_id=self.task_id,
            tool_call_id="call_1",
        )

        self.assertTrue(result["ok"])
        self.assertEqual(self.counter["calls"], 1)

        execution = self.journal.get_by_call(
            self.task_id,
            "call_1",
        )
        self.assertEqual(execution["status"], "completed")

        # Replaying the same call must not execute the handler again.
        replay = await self.registry.execute(
            "test_write",
            arguments,
            task_id=self.task_id,
            tool_call_id="call_1",
        )

        self.assertTrue(replay["replayed"])
        self.assertEqual(self.counter["calls"], 1)

    async def test_argument_mismatch_is_blocked(self):
        arguments = {"path": "first.txt"}

        with self.assertRaises(ApprovalRequired):
            await self.registry.execute(
                "test_write",
                arguments,
                task_id=self.task_id,
                tool_call_id="call_2",
            )

        with self.assertRaises(ValueError):
            self.journal.create(
                task_id=self.task_id,
                tool_call_id="call_2",
                tool_name="test_write",
                arguments={"path": "different.txt"},
            )

        self.assertEqual(self.counter["calls"], 0)


if __name__ == "__main__":
    unittest.main()
