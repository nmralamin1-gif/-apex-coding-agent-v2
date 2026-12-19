import unittest
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from apex.api.task_routes import router


TOKEN = "test-apex-token"


class FakeRepository:
    def __init__(self):
        self.tasks = {}
        self.events = []

    def create(self, title, description=None, project_id=None):
        task = {
            "id": "task-123",
            "title": title,
            "description": description,
            "status": "pending",
        }
        self.tasks[task["id"]] = task
        return task

    def get(self, task_id):
        return self.tasks.get(task_id)

    def get_events(self, task_id, limit=200):
        return self.events[:limit]

    def transition(self, task_id, target, payload=None):
        task = self.tasks[task_id]
        task["status"] = target.value
        return task


class FakeProviderRouter:
    def __init__(self, available=True):
        self._available = available

    def available(self):
        return ["default"] if self._available else []


class FakeOrchestrator:
    async def run(self, task_id, user_message, model=None):
        return {
            "task_id": task_id,
            "status": "completed",
            "content": "Task completed",
        }


class TaskAPITests(unittest.TestCase):
    def setUp(self):
        self.app = FastAPI()
        self.app.include_router(router)

        self.repository = FakeRepository()

        self.app.state.task_repository = self.repository
        self.app.state.provider_router = FakeProviderRouter()
        self.app.state.orchestrator = FakeOrchestrator()
        self.app.state.logger = SimpleNamespace(
            exception=lambda *args, **kwargs: None
        )

        self.token_patch = patch(
            "apex.api.task_routes.settings",
            SimpleNamespace(api_token=TOKEN),
        )
        self.token_patch.start()
        self.addCleanup(self.token_patch.stop)

        self.client = TestClient(self.app)

        self.headers = {
            "Authorization": f"Bearer {TOKEN}"
        }

    def test_missing_token_rejected(self):
        response = self.client.get("/api/tasks/task-123")

        self.assertEqual(response.status_code, 401)

    def test_invalid_token_rejected(self):
        response = self.client.get(
            "/api/tasks/task-123",
            headers={"Authorization": "Bearer wrong"},
        )

        self.assertEqual(response.status_code, 401)

    def test_create_task(self):
        response = self.client.post(
            "/api/tasks",
            headers=self.headers,
            json={"message": "Inspect project"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json()["task"]["id"],
            "task-123",
        )
        self.assertEqual(
            response.json()["execution"]["status"],
            "completed",
        )

    def test_create_task_without_provider(self):
        self.app.state.provider_router = FakeProviderRouter(
            available=False
        )

        response = self.client.post(
            "/api/tasks",
            headers=self.headers,
            json={"message": "Inspect project"},
        )

        self.assertEqual(response.status_code, 503)

    def test_get_missing_task(self):
        response = self.client.get(
            "/api/tasks/unknown",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 404)

    def test_get_task_events(self):
        self.repository.create("Test task")

        response = self.client.get(
            "/api/tasks/task-123/events",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)

    def test_cancel_pending_task(self):
        self.repository.create("Test task")

        response = self.client.post(
            "/api/tasks/task-123/cancel",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "cancelled")

    def test_cancel_running_task_rejected(self):
        self.repository.create("Test task")
        self.repository.tasks["task-123"]["status"] = "running"

        response = self.client.post(
            "/api/tasks/task-123/cancel",
            headers=self.headers,
        )

        self.assertEqual(response.status_code, 409)


if __name__ == "__main__":
    unittest.main()
