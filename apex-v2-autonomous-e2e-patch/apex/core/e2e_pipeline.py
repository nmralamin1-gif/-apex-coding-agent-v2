"""End-to-end wrapper around Apex's durable autonomous workflow and test runner."""
import asyncio
from apex.core.autonomous_workflow import AutonomousWorkflowEngine
from apex.verification.sandbox import ExecutionSandbox
from apex.core.config import settings

class E2EPipeline:
    def __init__(self, orchestrator, task_repository=None, plan_repository=None,
                 workspace_path=None):
        self.workflow = AutonomousWorkflowEngine(orchestrator, task_repository, plan_repository)
        self.sandbox = ExecutionSandbox(workspace_path or settings.workspace_dir)

    def create(self, request, title=None, model=None):
        return self.workflow.create(request, title, model=model)

    async def run_full(self, task_id):
        result = await self.workflow.run(task_id)
        if result.get("status") != "completed":
            return result
        # Keep blocking subprocess work off the async event loop.
        tests = await asyncio.to_thread(self.sandbox.run_tests, "unit")
        if tests.get("status") == "failed" or tests.get("status") == "timeout":
            return {"task_id": task_id, "status": "verification_failed",
                    "workflow": result, "tests": tests}
        return {"task_id": task_id, "status": "completed",
                "workflow": result, "tests": tests}

    async def resolve_approval(self, task_id, approval_id, decision):
        result = await self.workflow.resolve_approval(task_id, approval_id, decision)
        if result.get("status") != "completed":
            return result
        tests = await asyncio.to_thread(self.sandbox.run_tests, "unit")
        if tests.get("status") in {"failed", "timeout"}:
            return {"task_id": task_id, "status": "verification_failed",
                    "workflow": result, "tests": tests}
        return {"task_id": task_id, "status": "completed",
                "workflow": result, "tests": tests}

    def status(self, task_id):
        return self.workflow.status(task_id)
