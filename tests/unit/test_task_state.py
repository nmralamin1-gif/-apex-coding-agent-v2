import unittest
import uuid

from apex.memory.database import initialize_database
from apex.memory.task_repository import (
    TaskRepository,
    TaskNotFoundError,
)
from apex.memory.recovery import recover_interrupted_tasks
from apex.execution.state_machine import InvalidTransitionError


class TaskStateTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.repo = TaskRepository()
        self.task = self.repo.create(
            title="Test task " + str(uuid.uuid4())
        )
        self.task_id = self.task["id"]

    def test_create_task(self):
        self.assertEqual(self.task["status"], "pending")

    def test_transition_to_running(self):
        result = self.repo.transition(self.task_id, "running")
        self.assertEqual(result["status"], "running")

    def test_transition_to_completed(self):
        self.repo.transition(self.task_id, "running")
        result = self.repo.transition(self.task_id, "completed")
        self.assertEqual(result["status"], "completed")

    def test_invalid_transition(self):
        with self.assertRaises(InvalidTransitionError):
            self.repo.transition(self.task_id, "completed")

    def test_terminal_state_cannot_restart(self):
        self.repo.transition(self.task_id, "running")
        self.repo.transition(self.task_id, "completed")

        with self.assertRaises(InvalidTransitionError):
            self.repo.transition(self.task_id, "running")

    def test_task_events_recorded(self):
        self.repo.transition(self.task_id, "running")
        events = self.repo.get_events(self.task_id)

        self.assertEqual(len(events), 2)
        self.assertEqual(events[1]["event_type"], "status_changed")

    def test_missing_task(self):
        with self.assertRaises(TaskNotFoundError):
            self.repo.transition("missing-task", "running")

    def test_recovery(self):
        self.repo.transition(self.task_id, "running")

        recovered = recover_interrupted_tasks()

        self.assertGreaterEqual(recovered, 1)
        result = self.repo.get(self.task_id)
        self.assertEqual(result["status"], "failed")

        events = self.repo.get_events(self.task_id)
        self.assertEqual(
            events[-1]["event_type"],
            "task_recovery_required",
        )

    def test_list_tasks(self):
        tasks = self.repo.list_tasks(status="pending")
        self.assertTrue(any(t["id"] == self.task_id for t in tasks))


if __name__ == "__main__":
    unittest.main()
