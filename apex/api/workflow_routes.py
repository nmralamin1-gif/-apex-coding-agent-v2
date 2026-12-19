"""Authenticated API endpoints for durable autonomous workflows."""
import secrets
from fastapi import APIRouter, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from apex.core.config import settings

router = APIRouter(prefix="/api/workflows", tags=["workflows"])

class StartWorkflowRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    request: str = Field(min_length=1, max_length=20000)
    title: str | None = Field(default=None, max_length=160)
    model: str | None = Field(default=None, max_length=128)

class ResolveApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approval_id: str = Field(min_length=1, max_length=128)
    decision: str = Field(pattern="^(approve|reject)$")

def _auth(value):
    token = settings.api_token
    if not token:
        raise HTTPException(503, "API authentication is not configured")
    if not value or not value.startswith("Bearer ") or not secrets.compare_digest(value[7:], token):
        raise HTTPException(401, "Invalid bearer token")

@router.post("")
async def start_workflow(payload: StartWorkflowRequest, request: Request,
                         authorization: str | None = Header(default=None)):
    _auth(authorization)
    pipeline = request.app.state.e2e_pipeline
    task_id = pipeline.create(payload.request, payload.title, model=payload.model)
    result = await pipeline.run_full(task_id)
    return {"task_id": task_id, "execution": result, "workflow": pipeline.status(task_id)}

@router.get("/{task_id}")
async def get_workflow(task_id: str, request: Request,
                       authorization: str | None = Header(default=None)):
    _auth(authorization)
    result = request.app.state.e2e_pipeline.status(task_id)
    if result is None: raise HTTPException(404, "Workflow not found")
    return result

@router.post("/{task_id}/resolve-approval")
async def resolve_workflow_approval(task_id: str, payload: ResolveApprovalRequest,
                                    request: Request,
                                    authorization: str | None = Header(default=None)):
    _auth(authorization)
    try:
        return await request.app.state.e2e_pipeline.resolve_approval(
            task_id, payload.approval_id, payload.decision)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc


@router.get("/{task_id}/approval")
async def get_workflow_approval(task_id: str, request: Request,
                               authorization: str | None = Header(default=None)):
    _auth(authorization)
    details = request.app.state.e2e_pipeline.workflow.approval_details(task_id)
    if details is None:
        raise HTTPException(404, "No inspectable approval for this workflow")
    return details
