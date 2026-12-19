import unittest
import uuid

from apex.core.orchestrator import AgentOrchestrator
from apex.core.errors import AgentError
from apex.execution.approval import ApprovalManager
from apex.execution.registry import ToolRegistry, ToolDefinition
from apex.memory.approval_repository import ApprovalRepository
from apex.memory.database import initialize_database
from apex.memory.session_repository import SessionRepository
from apex.memory.task_repository import TaskRepository
from apex.memory.tool_execution_repository import ToolExecutionRepository
from apex.providers.base import ModelResponse, ToolCall
from apex.providers.router import ProviderRouter


class FakeProvider:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    async def generate(self, **kwargs):
        self.calls.append(kwargs)
        if not self.responses:
            raise RuntimeError("No mock response available")
        return self.responses.pop(0)


class OrchestratorResumeTests(unittest.IsolatedAsyncioTestCase):

    @classmethod
    def setUpClass(cls):
        initialize_database()

    def setUp(self):
        self.repo = TaskRepository()
        self.task = self.repo.create(
            title="Approval test " + str(uuid.uuid4())
        )

        self.approvals = ApprovalManager(ApprovalRepository())
        self.registry = ToolRegistry(
            approval_manager=self.approvals
        )
        self.sessions = SessionRepository()
        self.executions = ToolExecutionRepository()
        self.router = ProviderRouter()
        self.handler_calls = []

        self.registry.register(ToolDefinition(
            name="write_test",
            description="Protected write test",
            parameters={
                "type": "object",
                "properties": {
                    "value": {"type": "string"}
                },
                "required": ["value"],
                "additionalProperties": False,
            },
            handler=self._handler,
            permission="write",
        ))

    def _handler(self, value):
        self.handler_calls.append(value)
        return {"written": value}

    def _call(self, call_id, value):
        return ToolCall(
            id=call_id,
            name="write_test",
            arguments={"value": value},
        )

    def _agent(self, responses):
        provider = FakeProvider(responses)
        self.router.register("mock", provider, default=True)

        agent = AgentOrchestrator(
            self.router,
            self.registry,
            repository=self.repo,
        )
        return agent, provider

    async def test_approval_pauses_then_executes_once(self):
        agent, _ = self._agent([
            ModelResponse(
                content="",
                model="mock",
                finish_reason="tool_calls",
                tool_calls=[self._call("write_once", "alpha")],
            ),
            ModelResponse(
                content="Write completed",
                model="mock",
            ),
        ])

        paused = await agent.run(self.task["id"], "Write alpha")

        self.assertEqual(paused["status"], "waiting_approval")
        self.assertTrue(paused["request_id"])
        self.assertEqual(self.handler_calls, [])
        self.assertEqual(
            self.repo.get(self.task["id"])["status"],
            "waiting_tool",
        )
        self.assertEqual(
            self.sessions.get(self.task["id"])["status"],
            "waiting_approval",
        )

        execution = self.executions.get_by_call(
            self.task["id"], "write_once"
        )
        self.assertEqual(execution["status"], "pending")
        self.assertEqual(
            execution["approval_id"], paused["request_id"]
        )

        result = await agent.resume(
            self.task["id"],
            paused["request_id"],
            "approve",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.handler_calls, ["alpha"])
        self.assertEqual(
            self.repo.get(self.task["id"])["status"],
            "completed",
        )
        self.assertEqual(
            self.sessions.get(self.task["id"])["status"],
            "completed",
        )
        self.assertEqual(
            self.executions.get_by_call(
                self.task["id"], "write_once"
            )["status"],
            "completed",
        )

    async def test_rejection_never_runs_handler(self):
        agent, provider = self._agent([
            ModelResponse(
                content="",
                model="mock",
                finish_reason="tool_calls",
                tool_calls=[self._call("write_reject", "blocked")],
            ),
            ModelResponse(
                content="Operation rejected",
                model="mock",
            ),
        ])

        paused = await agent.run(
            self.task["id"], "Write blocked"
        )

        result = await agent.resume(
            self.task["id"],
            paused["request_id"],
            "reject",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(self.handler_calls, [])
        self.assertEqual(
            self.executions.get_by_call(
                self.task["id"], "write_reject"
            )["status"],
            "rejected",
        )

        tool_messages = [
            message
            for message in provider.calls[-1]["messages"]
            if message.role == "tool"
        ]
        self.assertTrue(any(
            "rejected" in message.content.lower()
            for message in tool_messages
        ))

    async def test_wrong_approval_id_is_rejected(self):
        agent, _ = self._agent([
            ModelResponse(
                content="",
                model="mock",
                finish_reason="tool_calls",
                tool_calls=[self._call("write_wrong", "secret")],
            ),
        ])

        paused = await agent.run(
            self.task["id"], "Write secret"
        )

        with self.assertRaises(AgentError):
            await agent.resume(
                self.task["id"],
                "not-the-request-id",
                "approve",
            )

        self.assertEqual(self.handler_calls, [])
        self.assertEqual(
            self.repo.get(self.task["id"])["status"],
            "waiting_tool",
        )
        self.assertEqual(
            self.executions.get_by_call(
                self.task["id"], "write_wrong"
            )["status"],
            "pending",
        )
        self.assertTrue(paused["request_id"])

    async def test_multiple_approvals_are_sequential(self):
        agent, _ = self._agent([
            ModelResponse(
                content="",
                model="mock",
                finish_reason="tool_calls",
                tool_calls=[
                    self._call("write_first", "first"),
                    self._call("write_second", "second"),
                ],
            ),
            ModelResponse(
                content="Both writes completed",
                model="mock",
            ),
        ])

        first = await agent.run(
            self.task["id"], "Write two values"
        )

        self.assertEqual(first["status"], "waiting_approval")
        self.assertEqual(first["tool_call_id"], "write_first")
        self.assertEqual(self.handler_calls, [])

        second = await agent.resume(
            self.task["id"],
            first["request_id"],
            "approve",
        )

        self.assertEqual(second["status"], "waiting_approval")
        self.assertEqual(second["tool_call_id"], "write_second")
        self.assertEqual(self.handler_calls, ["first"])

        result = await agent.resume(
            self.task["id"],
            second["request_id"],
            "approve",
        )

        self.assertEqual(result["status"], "completed")
        self.assertEqual(
            self.handler_calls,
            ["first", "second"],
        )

        for call_id in ("write_first", "write_second"):
            execution = self.executions.get_by_call(
                self.task["id"], call_id
            )
            self.assertEqual(execution["status"], "completed")


if __name__ == "__main__":
    unittest.main()
