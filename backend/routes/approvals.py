from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlalchemy.orm import Session

from backend.core.config import Settings, get_settings
from backend.core.security import AuthenticatedUser, get_current_user
from backend.database.models import (
    AgentLog,
    Approval,
    CalendarEvent,
    Conflict,
    EmailDraft,
    Execution,
    Task,
    UploadedFile,
    Workspace,
)
from backend.database.session import get_db
from backend.integrations.calendar import create_approved_calendar_event
from backend.integrations.gmail import send_approved_email
from backend.schemas.models import (
    AgentLogResponse,
    ApprovalDecisionRequest,
    ApprovalResponse,
    ExecutionResponse,
)
from backend.services import approval_service

router = APIRouter(tags=["Approvals, History & Agents"])


@router.get("/api/approvals", response_model=List[ApprovalResponse])
def get_approvals(
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return approval_service.list_approvals(
        db=db,
        user_id=current_user.user_id,
        workspace_id=workspace_id,
        status_filter=status_filter,
    )


@router.post("/api/approvals/{approval_id}/approve", response_model=ApprovalResponse)
def approve_endpoint(
    approval_id: uuid.UUID,
    payload: Optional[ApprovalDecisionRequest] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return approval_service.approve_action(
        db=db,
        user_id=current_user.user_id,
        approval_id=approval_id,
        decision=payload or ApprovalDecisionRequest(),
    )


@router.post("/api/approvals/{approval_id}/reject", response_model=ApprovalResponse)
def reject_endpoint(
    approval_id: uuid.UUID,
    payload: Optional[ApprovalDecisionRequest] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    return approval_service.reject_action(
        db=db,
        user_id=current_user.user_id,
        approval_id=approval_id,
        decision=payload or ApprovalDecisionRequest(),
    )


@router.get("/api/history", response_model=List[ExecutionResponse])
def get_execution_history(
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
    agent_name: Optional[str] = None,
    search: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    query = db.query(Execution).filter(Execution.user_id == current_user.user_id)
    if workspace_id:
        query = query.filter(Execution.workspace_id == workspace_id)
    if status_filter:
        query = query.filter(Execution.status == status_filter)
    if agent_name:
        query = query.filter(Execution.agent_name == agent_name)
    if search:
        pattern = f"%{search.strip()}%"
        query = query.filter(
            (Execution.action_type.ilike(pattern))
            | (Execution.error_details.ilike(pattern))
        )
    return query.order_by(Execution.executed_at.desc()).all()


@router.post("/api/history/{execution_id}/retry", response_model=ExecutionResponse)
async def retry_failed_execution(
    execution_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    execution = (
        db.query(Execution)
        .filter(Execution.id == execution_id, Execution.user_id == current_user.user_id)
        .first()
    )
    if not execution:
        raise HTTPException(status_code=404, detail="Execution record not found.")
    if execution.status != "Failed" or not execution.is_retryable:
        raise HTTPException(status_code=400, detail="Only retryable failed executions can be retried.")

    execution.retry_count += 1
    execution.executed_at = datetime.now(timezone.utc)
    db.commit()

    if execution.action_type == "send_email" and execution.approval_id:
        draft = (
            db.query(EmailDraft)
            .filter(EmailDraft.approval_id == execution.approval_id, EmailDraft.user_id == current_user.user_id)
            .first()
        )
        if not draft:
            raise HTTPException(status_code=404, detail="Linked email draft not found.")
        await send_approved_email(db, draft, current_user.user_id, settings)
    elif execution.action_type == "create_calendar_event" and execution.approval_id:
        cal = (
            db.query(CalendarEvent)
            .filter(CalendarEvent.approval_id == execution.approval_id, CalendarEvent.user_id == current_user.user_id)
            .first()
        )
        if not cal:
            raise HTTPException(status_code=404, detail="Linked calendar event not found.")
        await create_approved_calendar_event(db, cal, current_user.user_id, settings)
    else:
        raise HTTPException(status_code=400, detail=f"Retry not supported for action '{execution.action_type}'.")

    db.refresh(execution)
    return execution


@router.get("/api/agents/activity", response_model=List[AgentLogResponse])
def get_agent_activity(
    workspace_id: Optional[uuid.UUID] = None,
    agent_name: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    query = db.query(AgentLog).filter(AgentLog.user_id == current_user.user_id)
    if workspace_id:
        query = query.filter(AgentLog.workspace_id == workspace_id)
    if agent_name:
        query = query.filter(AgentLog.agent_name == agent_name)
    return query.order_by(AgentLog.created_at.desc()).limit(200).all()


@router.get("/api/dashboard/summary")
def get_dashboard_summary(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
) -> Dict[str, Any]:
    uid = current_user.user_id
    workspaces_count = db.query(func.count(Workspace.id)).filter(Workspace.user_id == uid).scalar() or 0
    files_count = db.query(func.count(UploadedFile.id)).filter(UploadedFile.user_id == uid).scalar() or 0
    tasks_total = db.query(func.count(Task.id)).filter(Task.user_id == uid).scalar() or 0
    tasks_done = db.query(func.count(Task.id)).filter(Task.user_id == uid, Task.status == "DONE").scalar() or 0
    unresolved_conflicts = (
        db.query(func.count(Conflict.id))
        .filter(Conflict.user_id == uid, Conflict.status == "unresolved")
        .scalar()
        or 0
    )
    pending_approvals = (
        db.query(func.count(Approval.id))
        .filter(Approval.user_id == uid, Approval.status == "pending")
        .scalar()
        or 0
    )
    executions_completed = (
        db.query(func.count(Execution.id))
        .filter(Execution.user_id == uid, Execution.status == "Completed")
        .scalar()
        or 0
    )
    executions_failed = (
        db.query(func.count(Execution.id))
        .filter(Execution.user_id == uid, Execution.status == "Failed")
        .scalar()
        or 0
    )

    return {
        "workspaces_count": workspaces_count,
        "files_count": files_count,
        "tasks_total": tasks_total,
        "tasks_done": tasks_done,
        "unresolved_conflicts": unresolved_conflicts,
        "pending_approvals": pending_approvals,
        "executions_completed": executions_completed,
        "executions_failed": executions_failed,
    }
