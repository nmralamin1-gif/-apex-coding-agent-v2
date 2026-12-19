import secrets

from fastapi import APIRouter, Header, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from apex.core.config import settings
from apex.execution.state_machine import TaskStatus


router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class CreateTaskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=20000)
    title: str | None = Field(default=None, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    model: str | None = Field(default=None, max_length=128)


def authenticate(authorization):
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

    if not secrets.compare_digest(supplied_token, configured_token):
        raise HTTPException(
            status_code=401,
            detail="Invalid API token",
        )


@router.post("")
async def create_task(
    payload: CreateTaskRequest,
    request: Request,
    authorization: str | None = Header(default=None),
):
    authenticate(authorization)

    message = payload.message.strip()

    if not message:
        raise HTTPException(
            status_code=422,
            detail="Message must not be empty",
        )

    state = request.app.state

    if not state.provider_router.available():
        raise HTTPException(
            status_code=503,
            detail="No model provider is configured",
        )

    title = payload.title.strip() if payload.title else message[:80]

    if not title:
        raise HTTPException(
            status_code=422,
            detail="Task title must not be empty",
        )

    task = state.task_repository.create(
        title=title,
        description=payload.description,
    )

    try:
        result = await state.orchestrator.run(
            task["id"],
            message,
            model=payload.model,
        )

        return {
            "task": state.task_repository.get(task["id"]),
            "execution": result,
        }

    except Exception:
        state.logger.exception(
            "Task execution failed: %s",
            task["id"],
        )

        return JSONResponse(
            status_code=502,
            content={
                "task_id": task["id"],
                "status": "failed",
                "detail": "Task execution failed. Check server logs.",
            },
        )


@router.get("/{task_id}")
async def get_task(
    task_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    authenticate(authorization)

    task = request.app.state.task_repository.get(task_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    return {"task": task}


@router.get("/{task_id}/workflow")
async def get_task_workflow(
    task_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    authenticate(authorization)
    if request.app.state.task_repository.get(task_id) is None:
        raise HTTPException(status_code=404, detail="Task not found")
    from apex.memory.workflow_repository import WorkflowRepository
    workflow = WorkflowRepository().get(task_id)
    return {"task_id": task_id, "workflow": workflow}


@router.get("/{task_id}/events")
async def get_task_events(
    task_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
    limit: int = Query(default=200, ge=1, le=1000),
):
    authenticate(authorization)

    repository = request.app.state.task_repository

    if repository.get(task_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    events = repository.get_events(task_id, limit=limit)

    return {
        "task_id": task_id,
        "events": events,
        "count": len(events),
    }


@router.post("/{task_id}/cancel")
async def cancel_task(
    task_id: str,
    request: Request,
    authorization: str | None = Header(default=None),
):
    authenticate(authorization)

    repository = request.app.state.task_repository
    task = repository.get(task_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Task not found",
        )

    if task["status"] != TaskStatus.PENDING.value:
        raise HTTPException(
            status_code=409,
            detail=(
                "Only pending tasks can be cancelled. "
                "Active task cancellation is not implemented yet."
            ),
        )

    try:
        updated = repository.transition(
            task_id,
            TaskStatus.CANCELLED,
            {"reason": "cancelled_by_api"},
        )

    except Exception as exc:
        raise HTTPException(
            status_code=409,
            detail="Task could not be cancelled",
        ) from exc

    return {
        "task_id": task_id,
        "status": updated["status"],
    }
