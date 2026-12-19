import uuid
import unittest

from apex.memory.database import get_connection, initialize_database
from apex.memory.task_repository import TaskRepository
from apex.memory.tool_execution_repository import ToolExecutionRepository


class ToolExecutionRepositoryTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.tasks = TaskRepository()
        self.repo = ToolExecutionRepository()

        task = self.tasks.create(
            title=f"[TEST] Execution {uuid.uuid4()}"
        )
        self.task_id = task["id"]

    def tearDown(self):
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

    def create_item(self, call_id="call_1"):
        return self.repo.create(
            task_id=self.task_id,
            tool_call_id=call_id,
            tool_name="test_write",
            arguments={"path": "test.txt"},
        )

    def test_create_pending(self):
        item = self.create_item()
        self.assertEqual(item["status"], "pending")

    def test_idempotent_create(self):
        first = self.create_item()
        second = self.create_item()

        self.assertEqual(first["id"], second["id"])

    def test_identity_collision(self):
        self.create_item()

        with self.assertRaises(ValueError):
            self.repo.create(
                self.task_id,
                "call_1",
                "different_tool",
                {"path": "test.txt"},
            )

    def test_complete_and_prevent_reexecution(self):
        item = self.create_item()

        self.assertTrue(self.repo.start(item["id"]))
        self.assertTrue(
            self.repo.complete(item["id"], {"ok": True})
        )
        self.assertFalse(self.repo.start(item["id"]))

        restored = self.repo.get(item["id"])
        self.assertEqual(restored["status"], "completed")
        self.assertEqual(restored["result"], {"ok": True})

    def test_rejection_blocks_execution(self):
        item = self.create_item()

        self.assertTrue(self.repo.reject(item["id"]))
        self.assertFalse(self.repo.start(item["id"]))

    def test_interruption_blocks_execution(self):
        item = self.create_item()

        self.assertTrue(self.repo.start(item["id"]))
        self.assertTrue(
            self.repo.interrupt(item["id"], "Test interruption")
        )
        self.assertFalse(self.repo.start(item["id"]))

    def test_approval_assignment(self):
        item = self.create_item()

        self.assertTrue(
            self.repo.set_approval(item["id"], "approval-123")
        )
        self.assertFalse(
            self.repo.set_approval(item["id"], "approval-456")
        )

    def test_list_for_task(self):
        self.create_item("call_1")
        self.create_item("call_2")

        items = self.repo.list_for_task(self.task_id)

        self.assertEqual(len(items), 2)


if __name__ == "__main__":
    unittest.main()
