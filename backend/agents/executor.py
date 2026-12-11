import hashlib
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy.orm import Session

from backend.database.models import (
    ActionPlan,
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


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def make_idempotency_key(*parts: str) -> str:
    raw = ":".join(str(p) for p in parts)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:48]


class ExecutorAgent:
    """
    Agent 3: Executes safe internal actions, creates email drafts & calendar previews,
    queues external actions in the Approval Center, and enforces idempotency + approval gates.
    """

    @staticmethod
    def _record_execution(
        db: Session,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        idempotency_key: str,
        action_type: str,
        status: str,
        approval_status: str = "not_required",
        action_plan_id: uuid.UUID | None = None,
        approval_id: uuid.UUID | None = None,
        result: Dict[str, Any] | None = None,
        error_details: str | None = None,
        is_retryable: bool = False,
    ) -> Execution:
        existing = db.query(Execution).filter(Execution.idempotency_key == idempotency_key).first()
        if existing:
            return existing

        execution = Execution(
            workspace_id=workspace_id,
            user_id=user_id,
            action_plan_id=action_plan_id,
            approval_id=approval_id,
            idempotency_key=idempotency_key,
            agent_name="EXECUTOR",
            action_type=action_type,
            status=status,
            approval_status=approval_status,
            result=result or {},
            error_details=error_details,
            is_retryable=is_retryable,
            executed_at=utcnow(),
        )
        db.add(execution)
        db.flush()
        return execution

    def run(
        self,
        db: Session,
        workspace: Workspace,
        user_id: uuid.UUID,
        planner_output: Dict[str, Any],
        files: List[UploadedFile],
        analysis_run_id: str,
    ) -> Dict[str, Any]:
        file_names = [f.filename for f in files]
        created_tasks: List[Task] = []
        created_conflicts: List[Conflict] = []
        created_plans: List[ActionPlan] = []
        created_approvals: List[Approval] = []
        created_drafts: List[EmailDraft] = []
        created_events: List[CalendarEvent] = []
        execution_results: List[Dict[str, Any]] = []

        # 1. Persist Action Plan steps
        plan_by_type: Dict[str, ActionPlan] = {}
        for step in planner_output.get("execution_plan", []):
            plan = ActionPlan(
                workspace_id=workspace.id,
                user_id=user_id,
                step_number=step["step_number"],
                action_name=step["action_name"],
                action_type=step["action_type"],
                description=step["description"],
                reason=step["reason"],
                risk_level=step["risk_level"],
                requires_approval=bool(step.get("requires_approval", False)),
                dependencies=step.get("dependencies", []),
                parameters=step.get("parameters", {}),
                status="awaiting_approval" if step.get("requires_approval") else "completed",
            )
            db.add(plan)
            db.flush()
            created_plans.append(plan)
            plan_by_type[step["action_type"]] = plan

            if not step.get("requires_approval"):
                idem_key = make_idempotency_key(str(workspace.id), analysis_run_id, "step", str(step["step_number"]), step["action_type"])
                ex = self._record_execution(
                    db=db,
                    workspace_id=workspace.id,
                    user_id=user_id,
                    idempotency_key=idem_key,
                    action_type=step["action_type"],
                    status="Completed",
                    approval_status="not_required",
                    action_plan_id=plan.id,
                    result={"step_number": step["step_number"], "action_name": step["action_name"]},
                )
                execution_results.append({"execution_id": str(ex.id), "action_type": ex.action_type, "status": ex.status})

        # 2. Persist extracted Tasks (deduplicated by workspace + normalized title)
        existing_tasks = (
            db.query(Task)
            .filter(Task.workspace_id == workspace.id, Task.user_id == user_id)
            .all()
        )
        tasks_by_title: Dict[str, Task] = {t.title.strip().lower(): t for t in existing_tasks}
        for t in planner_output.get("tasks", []):
            norm_title = t["title"].strip().lower()
            if norm_title in tasks_by_title:
                existing_task = tasks_by_title[norm_title]
                existing_task.description = t.get("description") or existing_task.description
                existing_task.owner = t.get("owner") or existing_task.owner or "Not specified"
                existing_task.deadline = t.get("deadline") or existing_task.deadline or "Not specified"
                existing_task.priority = t.get("priority", existing_task.priority)
                existing_task.risk_level = t.get("risk_level", existing_task.risk_level)
                existing_task.confidence_score = t.get("confidence_score")
                existing_task.confidence_breakdown = t.get("confidence_breakdown", {})
                existing_task.source_file = t.get("source_file") or existing_task.source_file
                existing_task.source_reference = t.get("source_reference") or existing_task.source_reference
                existing_task.requires_approval = bool(t.get("requires_approval", False))
                db.flush()
                created_tasks.append(existing_task)
                continue

            initial_status = "READY FOR REVIEW" if t.get("requires_approval") else "DETECTED"
            task = Task(
                workspace_id=workspace.id,
                user_id=user_id,
                title=t["title"].strip(),
                description=t.get("description"),
                owner=t.get("owner") or "Not specified",
                deadline=t.get("deadline") or "Not specified",
                priority=t.get("priority", "Medium"),
                status=initial_status,
                risk_level=t.get("risk_level", "LOW"),
                confidence_score=t.get("confidence_score"),
                confidence_breakdown=t.get("confidence_breakdown", {}),
                source_file=t.get("source_file"),
                source_reference=t.get("source_reference"),
                requires_approval=bool(t.get("requires_approval", False)),
            )
            db.add(task)
            db.flush()
            created_tasks.append(task)
            tasks_by_title[norm_title] = task

        # 3. Persist detected Conflicts
        for c in planner_output.get("conflicts", []):
            conflict = Conflict(
                workspace_id=workspace.id,
                user_id=user_id,
                conflict_type=c["conflict_type"],
                title=c["title"],
                description=c["description"],
                option_a_label=c.get("option_a_label"),
                option_a_value=c.get("option_a_value"),
                option_a_source=c.get("option_a_source"),
                option_b_label=c.get("option_b_label"),
                option_b_value=c.get("option_b_value"),
                option_b_source=c.get("option_b_source"),
                status="unresolved",
            )
            db.add(conflict)
            db.flush()
            created_conflicts.append(conflict)

        # 4. Prepare Email Drafts & require Approval before sending
        for idx, draft_data in enumerate(planner_output.get("email_drafts", []), start=1):
            related_title = (draft_data.get("related_task_title") or "").lower()
            related_task = tasks_by_title.get(related_title)

            draft = EmailDraft(
                workspace_id=workspace.id,
                user_id=user_id,
                task_id=related_task.id if related_task else None,
                recipient=draft_data.get("recipient") or "Not specified",
                recipient_evidence=draft_data.get("recipient_evidence"),
                subject=draft_data["subject"],
                body=draft_data["body"],
                related_deadline=draft_data.get("related_deadline") or "Not specified",
                status="draft",
            )
            db.add(draft)
            db.flush()

            approval = Approval(
                workspace_id=workspace.id,
                user_id=user_id,
                action_plan_id=plan_by_type.get("send_email").id if plan_by_type.get("send_email") else None,
                action_name=f"Send email: {draft.subject}",
                action_type="send_email",
                action_description=f"Send drafted email to {draft.recipient} regarding '{draft.subject}'.",
                requesting_agent="EXECUTOR",
                reason="External email communication requires explicit human approval before sending via Gmail.",
                risk_level="HIGH",
                related_files=file_names,
                expected_outcome=f"Email sent via Gmail to {draft.recipient}",
                payload={
                    "email_draft_id": str(draft.id),
                    "recipient": draft.recipient,
                    "subject": draft.subject,
                    "body": draft.body,
                },
                previous_status="pending",
                status="pending",
            )
            db.add(approval)
            db.flush()
            draft.approval_id = approval.id

            idem_key = make_idempotency_key(str(workspace.id), analysis_run_id, "email_draft", str(idx), str(draft.id))
            ex = self._record_execution(
                db=db,
                workspace_id=workspace.id,
                user_id=user_id,
                idempotency_key=idem_key,
                action_type="send_email",
                status="Awaiting Approval",
                approval_status="pending",
                approval_id=approval.id,
                result={"email_draft_id": str(draft.id), "recipient": draft.recipient},
            )
            created_drafts.append(draft)
            created_approvals.append(approval)
            execution_results.append({"execution_id": str(ex.id), "action_type": "send_email", "status": "Awaiting Approval"})

        # 5. Prepare Calendar Event previews & require Approval before creation
        for idx, ev_data in enumerate(planner_output.get("calendar_suggestions", []), start=1):
            related_title = (ev_data.get("related_task_title") or "").lower()
            related_task = tasks_by_title.get(related_title)
            event_time = ev_data.get("event_time")
            missing_time = not bool(event_time and str(event_time).strip())
            fingerprint = make_idempotency_key(
                str(user_id),
                ev_data["title"].strip().lower(),
                ev_data["event_date"].strip().lower(),
                (event_time or "").strip().lower(),
            )

            cal_event = CalendarEvent(
                workspace_id=workspace.id,
                user_id=user_id,
                task_id=related_task.id if related_task else None,
                title=ev_data["title"],
                description=ev_data.get("description"),
                event_date=ev_data["event_date"],
                event_time=event_time if not missing_time else None,
                duration_minutes=int(ev_data.get("duration_minutes") or 30),
                missing_time=missing_time,
                dedupe_fingerprint=fingerprint,
                status="suggested",
            )
            db.add(cal_event)
            db.flush()

            approval = Approval(
                workspace_id=workspace.id,
                user_id=user_id,
                action_plan_id=plan_by_type.get("create_calendar_event").id if plan_by_type.get("create_calendar_event") else None,
                action_name=f"Create calendar event: {cal_event.title}",
                action_type="create_calendar_event",
                action_description=(
                    f"Schedule '{cal_event.title}' on {cal_event.event_date}"
                    + (f" at {cal_event.event_time}" if cal_event.event_time else " (time missing — user input required)")
                ),
                requesting_agent="EXECUTOR",
                reason="Creating an external Google Calendar event requires explicit human approval.",
                risk_level="HIGH",
                related_files=file_names,
                expected_outcome=f"Google Calendar event created on {cal_event.event_date}",
                payload={
                    "calendar_event_id": str(cal_event.id),
                    "title": cal_event.title,
                    "event_date": cal_event.event_date,
                    "event_time": cal_event.event_time,
                    "missing_time": missing_time,
                },
                previous_status="pending",
                status="pending",
            )
            db.add(approval)
            db.flush()
            cal_event.approval_id = approval.id

            idem_key = make_idempotency_key(str(workspace.id), analysis_run_id, "calendar", str(idx), str(cal_event.id))
            ex = self._record_execution(
                db=db,
                workspace_id=workspace.id,
                user_id=user_id,
                idempotency_key=idem_key,
                action_type="create_calendar_event",
                status="Awaiting Approval",
                approval_status="pending",
                approval_id=approval.id,
                result={"calendar_event_id": str(cal_event.id), "missing_time": missing_time},
            )
            created_events.append(cal_event)
            created_approvals.append(approval)
            execution_results.append({"execution_id": str(ex.id), "action_type": "create_calendar_event", "status": "Awaiting Approval"})

        # Log executor summary
        log_status = "Awaiting Approval" if created_approvals else "Completed"
        db.add(
            AgentLog(
                workspace_id=workspace.id,
                user_id=user_id,
                agent_name="EXECUTOR",
                status=log_status,
                operation="Persisted tasks, conflicts, email drafts, calendar suggestions, and approval requests.",
                details={
                    "tasks_created": len(created_tasks),
                    "conflicts_created": len(created_conflicts),
                    "email_drafts_created": len(created_drafts),
                    "calendar_suggestions_created": len(created_events),
                    "approvals_requested": len(created_approvals),
                },
                started_at=utcnow(),
                completed_at=utcnow(),
            )
        )
        db.flush()

        return {
            "tasks_created": len(created_tasks),
            "conflicts_created": len(created_conflicts),
            "approvals_created": len(created_approvals),
            "email_drafts_created": len(created_drafts),
            "calendar_events_created": len(created_events),
            "execution_results": execution_results,
            "has_pending_approvals": len(created_approvals) > 0,
        }
