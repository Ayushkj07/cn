from datetime import datetime, timezone
from typing import List, Optional
import uuid

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.database.models import (
    ActionPlan,
    AgentLog,
    Approval,
    CalendarEvent,
    EmailDraft,
    Execution,
    Workspace,
)
from backend.schemas.models import ApprovalDecisionRequest


def list_approvals(
    db: Session,
    user_id: uuid.UUID,
    workspace_id: Optional[uuid.UUID] = None,
    status_filter: Optional[str] = None,
) -> List[Approval]:
    query = db.query(Approval).filter(Approval.user_id == user_id)
    if workspace_id:
        query = query.filter(Approval.workspace_id == workspace_id)
    if status_filter:
        query = query.filter(Approval.status == status_filter)
    return query.order_by(Approval.created_at.desc()).all()


def _sync_workspace_review_status(db: Session, workspace_id: uuid.UUID, user_id: uuid.UUID) -> None:
    pending_count = (
        db.query(Approval)
        .filter(
            Approval.workspace_id == workspace_id,
            Approval.user_id == user_id,
            Approval.status == "pending",
        )
        .count()
    )
    workspace = db.query(Workspace).filter(Workspace.id == workspace_id, Workspace.user_id == user_id).first()
    if workspace and workspace.status == "awaiting_review" and pending_count == 0:
        workspace.status = "completed"
        state = dict(workspace.shared_state or {})
        state["session_status"] = "completed"
        workspace.shared_state = state


def approve_action(
    db: Session,
    user_id: uuid.UUID,
    approval_id: uuid.UUID,
    decision: ApprovalDecisionRequest,
) -> Approval:
    approval = (
        db.query(Approval)
        .filter(Approval.id == approval_id, Approval.user_id == user_id)
        .first()
    )
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if approval.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request is already '{approval.status}'.",
        )

    now = datetime.now(timezone.utc)
    approval.previous_status = approval.status
    approval.status = "approved"
    approval.decision_notes = decision.notes
    approval.decided_by = user_id
    approval.decided_at = now

    if decision.edited_payload:
        merged = dict(approval.payload or {})
        merged.update(decision.edited_payload)
        approval.payload = merged

    # Update linked resources
    if approval.action_plan_id:
        plan = db.query(ActionPlan).filter(ActionPlan.id == approval.action_plan_id).first()
        if plan:
            plan.status = "approved"

    if approval.action_type == "send_email":
        draft_id = (approval.payload or {}).get("email_draft_id")
        if draft_id:
            draft = db.query(EmailDraft).filter(EmailDraft.id == uuid.UUID(str(draft_id)), EmailDraft.user_id == user_id).first()
            if draft:
                if decision.edited_payload:
                    if "recipient" in decision.edited_payload:
                        draft.recipient = decision.edited_payload["recipient"]
                    if "subject" in decision.edited_payload:
                        draft.subject = decision.edited_payload["subject"]
                    if "body" in decision.edited_payload:
                        draft.body = decision.edited_payload["body"]
                draft.status = "approved"

    elif approval.action_type == "create_calendar_event":
        event_id = (approval.payload or {}).get("calendar_event_id")
        if event_id:
            cal = db.query(CalendarEvent).filter(CalendarEvent.id == uuid.UUID(str(event_id)), CalendarEvent.user_id == user_id).first()
            if cal:
                if decision.edited_payload:
                    if "title" in decision.edited_payload:
                        cal.title = decision.edited_payload["title"]
                    if "event_date" in decision.edited_payload:
                        cal.event_date = decision.edited_payload["event_date"]
                    if "event_time" in decision.edited_payload:
                        cal.event_time = decision.edited_payload["event_time"]
                        cal.missing_time = not bool(cal.event_time and str(cal.event_time).strip())
                cal.status = "approved"

    execution = (
        db.query(Execution)
        .filter(Execution.approval_id == approval.id, Execution.user_id == user_id)
        .first()
    )
    if execution:
        execution.approval_status = "approved"
        execution.status = "Queued"

    db.add(
        AgentLog(
            workspace_id=approval.workspace_id,
            user_id=user_id,
            agent_name="EXECUTOR",
            status="Completed",
            operation=f"Human approved action: {approval.action_name}",
            details={"approval_id": str(approval.id), "action_type": approval.action_type},
            started_at=now,
            completed_at=now,
        )
    )

    _sync_workspace_review_status(db, approval.workspace_id, user_id)
    db.commit()
    db.refresh(approval)
    return approval


def reject_action(
    db: Session,
    user_id: uuid.UUID,
    approval_id: uuid.UUID,
    decision: ApprovalDecisionRequest,
) -> Approval:
    approval = (
        db.query(Approval)
        .filter(Approval.id == approval_id, Approval.user_id == user_id)
        .first()
    )
    if not approval:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Approval request not found.")
    if approval.status != "pending":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Approval request is already '{approval.status}'.",
        )

    now = datetime.now(timezone.utc)
    approval.previous_status = approval.status
    approval.status = "rejected"
    approval.decision_notes = decision.notes
    approval.decided_by = user_id
    approval.decided_at = now

    if approval.action_plan_id:
        plan = db.query(ActionPlan).filter(ActionPlan.id == approval.action_plan_id).first()
        if plan:
            plan.status = "rejected"

    if approval.action_type == "send_email":
        draft_id = (approval.payload or {}).get("email_draft_id")
        if draft_id:
            draft = db.query(EmailDraft).filter(EmailDraft.id == uuid.UUID(str(draft_id)), EmailDraft.user_id == user_id).first()
            if draft:
                draft.status = "rejected"

    elif approval.action_type == "create_calendar_event":
        event_id = (approval.payload or {}).get("calendar_event_id")
        if event_id:
            cal = db.query(CalendarEvent).filter(CalendarEvent.id == uuid.UUID(str(event_id)), CalendarEvent.user_id == user_id).first()
            if cal:
                cal.status = "rejected"

    execution = (
        db.query(Execution)
        .filter(Execution.approval_id == approval.id, Execution.user_id == user_id)
        .first()
    )
    if execution:
        execution.approval_status = "rejected"
        execution.status = "Rejected"

    db.add(
        AgentLog(
            workspace_id=approval.workspace_id,
            user_id=user_id,
            agent_name="EXECUTOR",
            status="Completed",
            operation=f"Human rejected action: {approval.action_name}",
            details={"approval_id": str(approval.id), "notes": decision.notes},
            started_at=now,
            completed_at=now,
        )
    )

    _sync_workspace_review_status(db, approval.workspace_id, user_id)
    db.commit()
    db.refresh(approval)
    return approval
