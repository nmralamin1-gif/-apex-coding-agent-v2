import asyncio
from contextlib import asynccontextmanager
import secrets

from fastapi import FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, HTMLResponse
from pathlib import Path
from pydantic import BaseModel, Field

from apex.core.config import settings
from apex.core.logging import configure_logging, get_logger
from apex.providers.factory import build_provider_router
from apex.execution.approval import ApprovalManager
from apex.execution.factory import build_tool_registry
from apex.core.orchestrator import AgentOrchestrator
from apex.memory.task_repository import TaskRepository
from apex.memory.database import (
    initialize_database,
    database_health,
)
from apex.memory.recovery import recover_interrupted_tasks
from apex.intelligence.project_analyzer import ProjectAnalyzer
from apex.core.planning import TaskPlanner
from apex.memory.plan_repository import PlanRepository
from apex.memory.project_repository import ProjectRepository
from apex.core.e2e_pipeline import E2EPipeline

logger = get_logger("apex.api")
app_logger = logger

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.prepare_directories()
    configure_logging()
    initialize_database()

    recovered_tasks = recover_interrupted_tasks()

    app.state.recovery = {
        "recovered_tasks": recovered_tasks,
        "completed": True,
    }

    logger.info(
        "Startup recovery completed: %s tasks marked for recovery",
        recovered_tasks,
    )

    app.state.provider_router = build_provider_router()

    app.state.approval_manager = ApprovalManager()

    app.state.tool_registry, app.state.workspace = (
        build_tool_registry(
            approval_manager=app.state.approval_manager,
        )
    )

    app.state.task_repository = TaskRepository()
    app.state.project_analyzer = ProjectAnalyzer(app.state.workspace)
    app.state.plan_repository = PlanRepository()
    app.state.project_repository = ProjectRepository()
    app.state.task_planner = TaskPlanner()
    app.state.orchestrator = AgentOrchestrator(
        app.state.provider_router,
        app.state.tool_registry,
        repository=app.state.task_repository,
    )

    app.state.e2e_pipeline = E2EPipeline(
        orchestrator=app.state.orchestrator,
        task_repository=app.state.task_repository,
        plan_repository=app.state.plan_repository,
        workspace_path=app.state.workspace.root,
    )

    app.state.logger = app_logger

    logger.info("Apex startup completed")

    yield

    router = app.state.provider_router

    for name in router.available():
        await router.get(name).close()

    logger.info("Apex shutdown completed")


app = FastAPI(
    title=settings.app_name,
    version=settings.version,
    description="Local Android Software Engineering Agent",
    lifespan=lifespan,
)


@app.get("/")
async def root():
    return {
        "name": settings.app_name,
        "version": settings.version,
        "status": "running",
    }


@app.get("/health")
async def health():
    try:
        database = database_health()

        recovery = getattr(
            app.state,
            "recovery",
            {"completed": False},
        )

        if not recovery.get("completed"):
            raise RuntimeError("Startup recovery incomplete")

        return {
            "status": "healthy",
            "version": settings.version,
            "database": database,
            "recovery": recovery,
        }

    except Exception:
        logger.exception("Health check failed")

        return JSONResponse(
            status_code=503,
            content={
                "status": "unhealthy",
                "database": {"status": "error"},
            },
        )


@app.get("/api/provider/status")
async def provider_status():
    router = app.state.provider_router

    return {
        "configured": bool(router.available()),
        "providers": router.available(),
        "default_provider": (
            "default" if router.available() else None
        ),
        "model_configured": bool(settings.model_name),
        "api_key_configured": bool(settings.api_key),
    }


def verify_api_token(authorization):
    configured_token = settings.api_token

    if not configured_token:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured",
        )

    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=401,
            detail="Bearer token required",
        )

    supplied_token = authorization[7:]

    if not secrets.compare_digest(
        supplied_token,
        configured_token,
    ):
        raise HTTPException(
            status_code=401,
            detail="Invalid API token",
        )


@app.get("/api/tasks/{task_id}/approvals")
async def list_task_approvals(
    task_id: str,
    authorization: str | None = Header(default=None),
):
    verify_api_token(authorization)

    task = app.state.task_repository.get(task_id)

    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    approvals = app.state.approval_manager.actionable(task_id)

    # Do not expose raw tool arguments through this endpoint.
    safe_approvals = [
        {
            "request_id": item["request_id"],
            "task_id": item["task_id"],
            "tool": item["tool"],
            "status": item["status"],
            "expires_at": item["expires_at"],
        }
        for item in approvals
    ]

    return {
        "task_id": task_id,
        "approvals": safe_approvals,
        "count": len(safe_approvals),
    }


async def resolve_task_approval(
    task_id,
    approval_id,
    decision,
    authorization,
):
    verify_api_token(authorization)

    task = app.state.task_repository.get(task_id)

    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")

    try:
        return await app.state.orchestrator.resume(
            task_id,
            approval_id,
            decision,
        )

    except HTTPException:
        raise

    except Exception as exc:
        from apex.core.errors import AgentError, ToolValidationError

        if isinstance(exc, (AgentError, ToolValidationError)):
            raise HTTPException(
                status_code=409,
                detail=str(exc),
            ) from exc

        logger.exception("Approval resolution failed")

        raise HTTPException(
            status_code=500,
            detail="Approval resolution failed",
        ) from exc


@app.post(
    "/api/tasks/{task_id}/approvals/{approval_id}/approve"
)
async def approve_task_tool(
    task_id: str,
    approval_id: str,
    authorization: str | None = Header(default=None),
):
    return await resolve_task_approval(
        task_id,
        approval_id,
        "approve",
        authorization,
    )


@app.post(
    "/api/tasks/{task_id}/approvals/{approval_id}/reject"
)
async def reject_task_tool(
    task_id: str,
    approval_id: str,
    authorization: str | None = Header(default=None),
):
    return await resolve_task_approval(
        task_id,
        approval_id,
        "reject",
        authorization,
    )


from apex.api.task_routes import router as task_router
from apex.api.workflow_routes import router as workflow_router

app.include_router(task_router)
app.include_router(workflow_router)


class AnalyzeProjectRequest(BaseModel):
    project_root: str = Field(default='.', min_length=1, max_length=512)

class CreatePlanRequest(BaseModel):
    request: str = Field(min_length=1, max_length=20000)
    project_context: dict = Field(default_factory=dict)

@app.get('/ui', response_class=HTMLResponse)
async def mobile_interface():
    ui_path = Path(__file__).resolve().parents[1] / 'interface' / 'index.html'
    return HTMLResponse(ui_path.read_text(encoding='utf-8'))

@app.post('/api/projects/analyze')
async def analyze_project(payload: AnalyzeProjectRequest, authorization: str | None = Header(default=None)):
    verify_api_token(authorization)
    try:
        return await asyncio.to_thread(
            app.state.project_analyzer.analyze, payload.project_root
        )
    except (ValueError, OSError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

@app.post('/api/plans')
async def create_plan(payload: CreatePlanRequest, authorization: str | None = Header(default=None)):
    verify_api_token(authorization)
    plan = app.state.task_planner.create_plan(payload.request, payload.project_context)
    return app.state.plan_repository.save(plan)

@app.get('/api/plans/{plan_id}')
async def get_plan(plan_id: str, authorization: str | None = Header(default=None)):
    verify_api_token(authorization)
    plan = app.state.plan_repository.get(plan_id)
    if plan is None:
        raise HTTPException(status_code=404, detail='Plan not found')
    return plan


@app.get('/api/projects')
async def list_projects(authorization: str | None = Header(default=None)):
    verify_api_token(authorization)
    projects = app.state.project_repository.list()
    return {'projects': projects, 'count': len(projects)}
