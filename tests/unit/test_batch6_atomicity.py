import unittest
import uuid
from unittest.mock import patch

from apex.core.orchestrator import AgentOrchestrator
from apex.memory.database import initialize_database
from apex.memory.session_repository import SessionRepository
from apex.memory.task_repository import TaskRepository
from apex.memory.workflow_repository import WorkflowRepository


class Batch6AtomicPersistenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.task = TaskRepository().create("Batch 6 atomicity " + str(uuid.uuid4()))
        self.agent = AgentOrchestrator.__new__(AgentOrchestrator)
        self.agent.sessions = SessionRepository()
        self.agent.workflows = WorkflowRepository()

    def _save(self, status, iteration):
        return self.agent._save_session(
            task_id=self.task["id"],
            history=[],
            pending_calls=[],
            model="atomic-test-model",
            iteration=iteration,
            tool_call_count=iteration,
            status=status,
        )

    def test_session_and_workflow_commit_together(self):
        session = self._save("active", 3)
        workflow = self.agent.workflows.get(self.task["id"])
        self.assertEqual(session["status"], "active")
        self.assertEqual(session["iteration"], 3)
        self.assertEqual(workflow["snapshot"]["status"], "active")
        self.assertEqual(workflow["snapshot"]["iteration"], 3)

    def test_workflow_write_failure_rolls_back_session_write(self):
        self._save("active", 1)
        before_session = self.agent.sessions.get(self.task["id"])
        before_workflow = self.agent.workflows.get(self.task["id"])

        original_save = self.agent.workflows.save

        def fail_after_snapshot_write(*args, **kwargs):
            original_save(*args, **kwargs)
            raise RuntimeError("injected failure after workflow write")

        with patch.object(self.agent.workflows, "save", side_effect=fail_after_snapshot_write):
            with self.assertRaisesRegex(RuntimeError, "injected failure"):
                self._save("completed", 9)

        after_session = self.agent.sessions.get(self.task["id"])
        after_workflow = self.agent.workflows.get(self.task["id"])
        self.assertEqual(after_session["status"], before_session["status"])
        self.assertEqual(after_session["iteration"], before_session["iteration"])
        self.assertEqual(after_workflow["snapshot"], before_workflow["snapshot"])
        self.assertEqual(after_workflow["version"], before_workflow["version"])


if __name__ == "__main__":
    unittest.main()
