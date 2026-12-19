"""Durable multi-stage workflow built on Apex's existing task/orchestrator APIs.

Each plan step receives its own child task because AgentOrchestrator.run() is
intentionally single-start per task. Approval and recovery remain owned by the
existing orchestrator and execution journal.
"""
import json
import logging
from dataclasses import dataclass

from apex.core.planning import TaskPlanner
from apex.execution.state_machine import TaskStatus
from apex.memory.database import transaction, utc_now
from apex.memory.plan_repository import PlanRepository
from apex.memory.task_repository import TaskRepository

log = logging.getLogger("apex.autonomous_workflow")


@dataclass
class WorkflowRecord:
    task_id: str
    plan_id: str
    status: str
    current_step: int
    child_task_id: str | None
    approval_id: str | None
    step_results: list
    created_at: str
    updated_at: str


class AutonomousWorkflowEngine:
    """Execute a persisted plan sequentially using durable child tasks."""

    TERMINAL = {"completed", "failed", "cancelled"}

    def __init__(self, orchestrator, task_repository=None, plan_repository=None):
        self.orchestrator = orchestrator
        self.tasks = task_repository or TaskRepository()
        self.plans = plan_repository or PlanRepository()

    def _load(self, task_id):
        with transaction() as db:
            row = db.execute(
                "SELECT * FROM autonomous_workflows WHERE task_id=?", (task_id,)
            ).fetchone()
        if row is None:
            return None
        item = dict(row)
        item["step_results"] = json.loads(item.pop("step_results_json"))
        return item

    def _save(self, state):
        now = utc_now()
        state["updated_at"] = now
        with transaction() as db:
            db.execute(
                """INSERT INTO autonomous_workflows
                (task_id,plan_id,status,current_step,child_task_id,approval_id,model,
                 step_results_json,created_at,updated_at)
                VALUES (?,?,?,?,?,?,?,?,?,?)
                ON CONFLICT(task_id) DO UPDATE SET
                 status=excluded.status,current_step=excluded.current_step,
                 child_task_id=excluded.child_task_id,approval_id=excluded.approval_id,model=excluded.model,
                 step_results_json=excluded.step_results_json,updated_at=excluded.updated_at""",
                (state["task_id"], state["plan_id"], state["status"],
                 state["current_step"], state.get("child_task_id"),
                 state.get("approval_id"), state.get("model"),
                 json.dumps(state.get("step_results", []), ensure_ascii=False),
                 state["created_at"], now),
            )
        return self._load(state["task_id"])

    def create(self, request, title=None, project_id=None, model=None):
        if not isinstance(request, str) or not request.strip():
            raise ValueError("request must be a non-empty string")
        parent = self.tasks.create(title or request.strip()[:120], request.strip(), project_id)
        plan = TaskPlanner().create_plan(request.strip())
        saved = self.plans.save(plan)
        self.tasks.transition(parent["id"], TaskStatus.RUNNING,
                              {"reason": "autonomous_workflow_started"})
        now = utc_now()
        state = {
            "task_id": parent["id"], "plan_id": saved["id"],
            "status": "active", "current_step": 0, "child_task_id": None,
            "approval_id": None, "step_results": [],
            "created_at": now, "updated_at": now, "model": model,
        }
        self._save(state)
        return parent["id"]

    def _plan(self, state):
        saved = self.plans.get(state["plan_id"])
        if not saved:
            raise ValueError("Workflow plan is missing")
        return saved["plan"]

    @staticmethod
    def _step_prompt(plan, index):
        step = plan["steps"][index]
        criteria = "\n".join(f"- {x}" for x in plan.get("acceptance_criteria", []))
        original_request = plan.get("request", "").strip()
        return (
            "ORIGINAL USER REQUEST (authoritative task; do not lose or reinterpret it):\n"
            f"{original_request}\n\n"
            f"You are executing step {index + 1}/{len(plan['steps'])}: {step['title']}\n\n"
            f"Step instructions: {step['description']}\n\n"
            "Apply this step specifically to the original user request above. "
            "Do not claim that no implementation task was provided when the original request is present. "
            "Preserve all explicit paths, constraints, and acceptance conditions from that request.\n\n"
            f"Acceptance criteria:\n{criteria}\n\n"
            "Respect Apex tool permissions and approval gates. Do not claim work that was not done."
        )

    async def _continue(self, task_id):
        state = self._load(task_id)
        plan = self._plan(state)
        steps = plan.get("steps", [])
        while state["current_step"] < len(steps):
            index = state["current_step"]
            child_id = state.get("child_task_id")
            if not child_id:
                step = steps[index]
                child = self.tasks.create(
                    title=f"[{index + 1}/{len(steps)}] {step['title']}",
                    description=f"Parent workflow: {task_id}\n{step['description']}",
                )
                child_id = child["id"]
                state["child_task_id"] = child_id
                self._save(state)
                result = await self.orchestrator.run(
                    child_id, self._step_prompt(plan, index), model=state.get("model")
                )
            else:
                # A child id is retained only while waiting for approval.
                return {"task_id": task_id, "status": "waiting_approval",
                        "child_task_id": child_id, "approval_id": state.get("approval_id")}

            if result.get("status") == "waiting_approval":
                state["status"] = "waiting_approval"
                state["approval_id"] = result.get("request_id")
                self._save(state)
                return {"task_id": task_id, "status": "waiting_approval",
                        "child_task_id": child_id, "approval_id": state["approval_id"],
                        "step": index + 1, "total_steps": len(steps)}
            if result.get("status") != "completed":
                state["status"] = "failed"
                state["step_results"].append({"step": index, "status": "failed",
                                               "error": result.get("content", "Child task failed")})
                self._save(state)
                self.tasks.transition(task_id, TaskStatus.FAILED,
                                      {"reason": "autonomous_step_failed", "step": index})
                return {"task_id": task_id, "status": "failed", "step": index + 1,
                        "error": result.get("content", "Child task failed")}
            state["step_results"].append({"step": index, "title": steps[index]["title"],
                                           "status": "completed", "child_task_id": child_id,
                                           "content": result.get("content", "")[:3000]})
            state["current_step"] += 1
            state["child_task_id"] = None
            state["approval_id"] = None
            self._save(state)

        state["status"] = "completed"
        self._save(state)
        self.tasks.transition(task_id, TaskStatus.COMPLETED,
                              {"reason": "autonomous_workflow_completed",
                               "steps_completed": len(state["step_results"])})
        return {"task_id": task_id, "status": "completed",
                "steps_completed": len(state["step_results"]), "plan_id": state["plan_id"]}

    async def run(self, task_id):
        state = self._load(task_id)
        if state is None:
            raise ValueError("Autonomous workflow not found")
        if state["status"] in self.TERMINAL:
            return {"task_id": task_id, "status": state["status"]}
        if state["status"] == "waiting_approval":
            return {"task_id": task_id, "status": "waiting_approval",
                    "child_task_id": state["child_task_id"], "approval_id": state["approval_id"]}
        return await self._continue(task_id)

    async def resolve_approval(self, task_id, approval_id, decision):
        state = self._load(task_id)
        if not state or state["status"] != "waiting_approval":
            raise ValueError("Workflow is not waiting for approval")
        if not approval_id or approval_id != state.get("approval_id"):
            raise ValueError("Approval ID does not match workflow")
        child_id = state["child_task_id"]
        result = await self.orchestrator.resume(child_id, approval_id, decision)
        if result.get("status") == "waiting_approval":
            state["approval_id"] = result.get("request_id")
            self._save(state)
            return {"task_id": task_id, "status": "waiting_approval",
                    "child_task_id": child_id, "approval_id": state["approval_id"]}
        if result.get("status") != "completed":
            state["status"] = "failed"
            state["approval_id"] = None
            self._save(state)
            self.tasks.transition(task_id, TaskStatus.FAILED,
                                  {"reason": "approval_resolution_failed"})
            return {"task_id": task_id, "status": "failed"}
        plan = self._plan(state)
        idx = state["current_step"]
        state["step_results"].append({"step": idx, "title": plan["steps"][idx]["title"],
                                       "status": "completed", "child_task_id": child_id,
                                       "content": result.get("content", "")[:3000]})
        state["current_step"] += 1
        state["child_task_id"] = None
        state["approval_id"] = None
        state["status"] = "active"
        self._save(state)
        return await self._continue(task_id)

    def status(self, task_id):
        state = self._load(task_id)
        if not state:
            return None
        plan = self._plan(state)
        return {"task_id": task_id, "status": state["status"],
                "current_step": state["current_step"],
                "total_steps": len(plan.get("steps", [])),
                "child_task_id": state.get("child_task_id"),
                "approval_id": state.get("approval_id"),
                "step_results": state.get("step_results", []),
                "plan_id": state["plan_id"]}
