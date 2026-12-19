import uuid
import unittest

from apex.memory.database import initialize_database
from apex.memory.task_repository import TaskRepository
from apex.memory.workflow_repository import WorkflowRepository


class WorkflowRepositoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.task = TaskRepository().create("Workflow snapshot " + str(uuid.uuid4()))
        self.repo = WorkflowRepository()

    def test_save_and_load_snapshot(self):
        saved = self.repo.save(self.task["id"], "active", iteration=2,
                               tool_call_count=3, pending_count=1,
                               model="mock-model")
        self.assertEqual(saved["snapshot"]["status"], "active")
        self.assertEqual(saved["snapshot"]["iteration"], 2)
        self.assertEqual(saved["snapshot"]["pending_count"], 1)
        self.assertEqual(saved["version"], 1)

    def test_updates_increment_version(self):
        first = self.repo.save(self.task["id"], "active")
        second = self.repo.save(self.task["id"], "completed", iteration=1)
        self.assertEqual(second["version"], first["version"] + 1)
        self.assertEqual(self.repo.get(self.task["id"])["snapshot"]["status"], "completed")

    def test_rejects_invalid_status_and_counters(self):
        with self.assertRaises(ValueError):
            self.repo.save(self.task["id"], "unknown")
        with self.assertRaises(ValueError):
            self.repo.save(self.task["id"], "active", iteration=-1)
        with self.assertRaises(ValueError):
            self.repo.save(self.task["id"], "active", pending_count=True)

    def test_missing_task_rejected(self):
        with self.assertRaises(ValueError):
            self.repo.save("missing-task", "active")

    def test_list_limit_is_bounded(self):
        with self.assertRaises(ValueError):
            self.repo.list_active(501)


if __name__ == "__main__":
    unittest.main()
