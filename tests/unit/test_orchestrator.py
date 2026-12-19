import unittest
import uuid
from unittest.mock import AsyncMock

from apex.core.orchestrator import AgentOrchestrator
from apex.providers.base import ModelResponse, ToolCall
from apex.providers.router import ProviderRouter
from apex.execution.registry import ToolRegistry, ToolDefinition
from apex.memory.task_repository import TaskRepository
from apex.memory.database import initialize_database


class FakeProvider:

    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def generate(self, **kwargs):
        self.calls.append(kwargs)

        if not self.responses:
            raise RuntimeError("No mock response available")

        return self.responses.pop(0)


class OrchestratorTests(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.repo = TaskRepository()
        self.task = self.repo.create(
            title="Orchestrator test " + str(uuid.uuid4())
        )

        self.registry = ToolRegistry()

        self.registry.register(
            ToolDefinition(
                name="test_tool",
                description="Return test result",
                parameters={
                    "type": "object",
                    "properties": {},
                    "required": [],
                    "additionalProperties": False,
                },
                handler=lambda: {"message": "tool worked"},
            )
        )

        self.router = ProviderRouter()

    async def test_direct_answer(self):
        provider = FakeProvider([
            ModelResponse(
                content="Task completed",
                model="mock-model",
            )
        ])

        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )

        result = await agent.run(
            self.task["id"],
            "Explain the project",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["content"], "Task completed")
        self.assertEqual(result["iterations"], 1)

        task = self.repo.get(self.task["id"])
        self.assertEqual(task["status"], "completed")

        from apex.memory.workflow_repository import WorkflowRepository
        workflow = WorkflowRepository().get(self.task["id"])
        self.assertIsNotNone(workflow)
        self.assertEqual(workflow["snapshot"]["status"], "completed")
        self.assertEqual(workflow["snapshot"]["iteration"], 1)

    async def test_tool_call_cycle(self):
        provider = FakeProvider([
            ModelResponse(
                content="",
                model="mock-model",
                finish_reason="tool_calls",
                tool_calls=[
                    ToolCall(
                        id="call_1",
                        name="test_tool",
                        arguments={},
                    )
                ],
            ),
            ModelResponse(
                content="Tool successfully executed",
                model="mock-model",
            ),
        ])

        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )

        result = await agent.run(
            self.task["id"],
            "Run the test tool",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["iterations"], 2)
        self.assertEqual(result["tool_calls"], 1)

        self.assertEqual(len(provider.calls), 2)

        second_messages = provider.calls[1]["messages"]

        self.assertTrue(
            any(message.role == "tool" for message in second_messages)
        )

    async def test_tool_error_is_returned_to_model(self):
        provider = FakeProvider([
            ModelResponse(
                content="",
                model="mock-model",
                tool_calls=[
                    ToolCall(
                        id="call_bad",
                        name="missing_tool",
                        arguments={},
                    )
                ],
            ),
            ModelResponse(
                content="Tool was unavailable",
                model="mock-model",
            ),
        ])

        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )

        result = await agent.run(
            self.task["id"],
            "Try a missing tool",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(result["tool_calls"], 1)

        tool_messages = [
            message
            for message in provider.calls[1]["messages"]
            if message.role == "tool"
        ]

        self.assertEqual(len(tool_messages), 1)
        self.assertIn("Unknown tool", tool_messages[0].content)


    async def test_malformed_tool_arguments_are_returned_to_model_without_execution(self):
        provider = FakeProvider([
            ModelResponse(
                content="",
                model="mock-model",
                tool_calls=[ToolCall(
                    id="call_malformed",
                    name="test_tool",
                    arguments={},
                    parse_error="Tool arguments contain invalid JSON; return valid JSON object arguments.",
                )],
            ),
            ModelResponse(content="Recovered after correcting arguments", model="mock-model"),
        ])
        self.router.register("mock", provider, default=True)
        agent = AgentOrchestrator(self.router, self.registry, repository=self.repo)
        result = await agent.run(self.task["id"], "Run tool with malformed arguments")
        self.assertEqual(result["status"], "completed")
        tool_messages = [m for m in provider.calls[1]["messages"] if m.role == "tool"]
        self.assertEqual(len(tool_messages), 1)
        self.assertIn("invalid JSON", tool_messages[0].content)

    async def test_max_iterations(self):
        provider = FakeProvider([
            ModelResponse(
                content="",
                model="mock-model",
                tool_calls=[
                    ToolCall(
                        id=f"call_{i}",
                        name="test_tool",
                        arguments={},
                    )
                ],
            )
            for i in range(3)
        ])

        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
            max_iterations=2,
        )

        with self.assertRaises(Exception):
            await agent.run(
                self.task["id"],
                "Keep calling tools",
            )

        task = self.repo.get(self.task["id"])
        self.assertEqual(task["status"], "failed")


    async def test_provider_failure_marks_task_and_session_failed(self):
        from apex.core.errors import ProviderError
        from apex.memory.session_repository import SessionRepository

        class FailingProvider:
            async def generate(self, **kwargs):
                raise ProviderError("Provider request failed safely")

        self.router.register("failing", FailingProvider(), default=True)
        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )

        with self.assertRaises(ProviderError):
            await agent.run(self.task["id"], "Run a provider-backed task")

        self.assertEqual(
            self.repo.get(self.task["id"])["status"],
            "failed",
        )
        session = SessionRepository().get(self.task["id"])
        self.assertEqual(session["status"], "failed")

    async def test_task_not_found(self):
        provider = FakeProvider([])
        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )

        with self.assertRaises(Exception):
            await agent.run("missing-task", "Hello")


if __name__ == "__main__":
    unittest.main()
