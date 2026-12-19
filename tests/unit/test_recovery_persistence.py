import unittest
import uuid

from apex.execution.approval import ApprovalManager
from apex.memory.approval_repository import ApprovalRepository
from apex.memory.database import initialize_database
from apex.memory.recovery import recover_interrupted_tasks
from apex.memory.session_repository import SessionRepository
from apex.memory.task_repository import TaskRepository
from apex.memory.tool_execution_repository import ToolExecutionRepository


class RecoveryPersistenceTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.tasks = TaskRepository()
        self.sessions = SessionRepository()
        self.executions = ToolExecutionRepository()
        self.approvals = ApprovalManager(ApprovalRepository())

        self.task = self.tasks.create(
            title="Recovery test " + str(uuid.uuid4())
        )
        self.task_id = self.task["id"]

    def test_valid_pending_approval_survives_recovery(self):
        self.tasks.transition(self.task_id, "running")
        self.tasks.transition(self.task_id, "waiting_tool")

        arguments = {"path": "example.txt", "content": "test"}

        approval_id = self.approvals.request(
            "write_file",
            arguments,
            task_id=self.task_id,
        )

        execution = self.executions.create(
            task_id=self.task_id,
            tool_call_id="call_recovery_1",
            tool_name="write_file",
            arguments=arguments,
        )

        self.executions.set_approval(
            execution["id"],
            approval_id,
        )

        self.sessions.save(
            task_id=self.task_id,
            history=[
                {"role": "user", "content": "Write a file"}
            ],
            pending_calls=[
                {
                    "id": "call_recovery_1",
                    "name": "write_file",
                    "arguments": arguments,
                    "approval_id": approval_id,
                }
            ],
            model="mock",
            iteration=1,
            tool_call_count=1,
            status="waiting_approval",
        )

        recovered = recover_interrupted_tasks()

        self.assertEqual(recovered, 0)
        self.assertEqual(
            self.tasks.get(self.task_id)["status"],
            "waiting_tool",
        )
        self.assertEqual(
            self.sessions.get(self.task_id)["status"],
            "waiting_approval",
        )
        self.assertEqual(
            self.executions.get_by_call(
                self.task_id,
                "call_recovery_1",
            )["status"],
            "pending",
        )

        pending = self.approvals.pending(self.task_id)
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0]["request_id"], approval_id)

    def test_approved_approval_survives_recovery_without_auto_execution(self):
        self.tasks.transition(self.task_id, "running")
        self.tasks.transition(self.task_id, "waiting_tool")

        arguments = {"path": "approved.txt", "content": "safe"}
        approval_id = self.approvals.request(
            "write_file",
            arguments,
            task_id=self.task_id,
        )

        execution = self.executions.create(
            task_id=self.task_id,
            tool_call_id="call_recovery_approved",
            tool_name="write_file",
            arguments=arguments,
        )
        self.executions.set_approval(execution["id"], approval_id)

        self.sessions.save(
            task_id=self.task_id,
            history=[{"role": "user", "content": "Write a file"}],
            pending_calls=[{
                "id": "call_recovery_approved",
                "name": "write_file",
                "arguments": arguments,
                "approval_id": approval_id,
            }],
            model="mock",
            iteration=1,
            tool_call_count=1,
            status="waiting_approval",
        )

        self.approvals.approve(approval_id)
        recovered = recover_interrupted_tasks()

        self.assertGreaterEqual(recovered, 0)
        self.assertEqual(self.tasks.get(self.task_id)["status"], "waiting_tool")
        self.assertEqual(self.sessions.get(self.task_id)["status"], "waiting_approval")
        self.assertEqual(
            self.executions.get_by_call(
                self.task_id, "call_recovery_approved"
            )["status"],
            "pending",
        )

        actionable = self.approvals.actionable(self.task_id)
        self.assertEqual(len(actionable), 1)
        self.assertEqual(actionable[0]["status"], "approved")
        # Recovery preserves state; it must never execute a tool automatically.

    def test_approval_consumption_is_bound_to_task_atomically(self):
        arguments = {"path": "bound.txt", "content": "x"}
        approval_id = self.approvals.request(
            "write_file", arguments, task_id=self.task_id
        )
        self.approvals.approve(approval_id)

        self.assertFalse(
            self.approvals.consume(
                approval_id,
                "write_file",
                arguments,
                task_id="another-task",
            )
        )
        self.assertTrue(
            self.approvals.consume(
                approval_id,
                "write_file",
                arguments,
                task_id=self.task_id,
            )
        )
        self.assertFalse(
            self.approvals.consume(
                approval_id,
                "write_file",
                arguments,
                task_id=self.task_id,
            )
        )

    def test_expired_or_invalid_approval_fails_closed(self):
        self.tasks.transition(self.task_id, "running")
        self.tasks.transition(self.task_id, "waiting_tool")

        self.sessions.save(
            task_id=self.task_id,
            history=[],
            pending_calls=[
                {
                    "id": "missing_call",
                    "name": "write_file",
                    "arguments": {},
                    "approval_id": "missing_approval",
                }
            ],
            model="mock",
            iteration=1,
            tool_call_count=1,
            status="waiting_approval",
        )

        recover_interrupted_tasks()

        self.assertEqual(
            self.tasks.get(self.task_id)["status"],
            "failed",
        )
        self.assertEqual(
            self.sessions.get(self.task_id)["status"],
            "failed",
        )


if __name__ == "__main__":
    unittest.main()
