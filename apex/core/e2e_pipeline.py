"""End-to-end wrapper around Apex's durable autonomous workflow and test runner."""
import asyncio
import re
from pathlib import Path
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

    def _project_root_for_task(self, task_id):
        state = self.workflow._load(task_id)
        plan = self.workflow._plan(state)
        request = plan.get("request", "")
        match = re.search(r"\bworkspace/([A-Za-z0-9._/-]+)", request)
        if not match:
            return self.sandbox.runner.workspace
        relative = match.group(1).rstrip(".,;:)]}\"'")
        candidate = (self.sandbox.runner.workspace / relative).resolve()
        try:
            candidate.relative_to(self.sandbox.runner.workspace)
        except ValueError:
            raise ValueError("Requested project path escapes the configured workspace")
        return candidate

    async def run_full(self, task_id):
        result = await self.workflow.run(task_id)
        if result.get("status") != "completed":
            return result
        # Keep blocking subprocess work off the async event loop.
        project_root = self._project_root_for_task(task_id)
        tests = await asyncio.to_thread(self.sandbox.run_tests, "unit", project_root)
        if tests.get("status") == "failed" or tests.get("status") == "timeout":
            return {"task_id": task_id, "status": "verification_failed",
                    "workflow": result, "tests": tests}
        return {"task_id": task_id, "status": "completed",
                "workflow": result, "tests": tests}

    async def resolve_approval(self, task_id, approval_id, decision):
        result = await self.workflow.resolve_approval(task_id, approval_id, decision)
        if result.get("status") != "completed":
            return result
        project_root = self._project_root_for_task(task_id)
        tests = await asyncio.to_thread(self.sandbox.run_tests, "unit", project_root)
        if tests.get("status") in {"failed", "timeout"}:
            return {"task_id": task_id, "status": "verification_failed",
                    "workflow": result, "tests": tests}
        return {"task_id": task_id, "status": "completed",
                "workflow": result, "tests": tests}

    def status(self, task_id):
        return self.workflow.status(task_id)
