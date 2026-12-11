import uuid
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.core.config import Settings, get_settings
from backend.core.security import AuthenticatedUser, get_current_user
from backend.database.models import UploadedFile
from backend.database.session import Base, get_db
from backend.main import app
from backend.processors.pdf_processor import ProcessedDocument
from backend.schemas.agents import (
    ConfidenceBreakdown,
    ContextSnapshotSchema,
    PlannedStep,
    PlannedTask,
    PlannerOutputSchema,
)
from backend.agents.planner import PlannerAgent

USER_A_ID = uuid.UUID("11111111-1111-1111-1111-111111111111")
USER_B_ID = uuid.UUID("22222222-2222-2222-2222-222222222222")


@pytest.fixture()
def test_context():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    active_user = {"user": AuthenticatedUser(user_id=USER_A_ID, email="usera@example.com")}

    def override_get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def override_get_user():
        return active_user["user"]

    test_settings = Settings(
        APP_ENV="test",
        DATABASE_URL="sqlite://",
        SUPABASE_URL="https://example.supabase.co",
        SUPABASE_ANON_KEY="test-anon",
        SUPABASE_SERVICE_ROLE_KEY="test-service",
        GEMINI_API_KEY="test-gemini-key",
        AI_PROVIDER="gemini",
        TOKEN_ENCRYPTION_KEY="MDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDA=",
    )

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = override_get_user
    app.dependency_overrides[get_settings] = lambda: test_settings

    client = TestClient(app)
    yield client, TestingSession, active_user, test_settings

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def test_health_and_system_status_report_missing_credentials_honestly():
    unconfigured = Settings(
        DATABASE_URL="",
        SUPABASE_URL="",
        GEMINI_API_KEY="",
        GOOGLE_CLIENT_ID="",
    )
    app.dependency_overrides[get_settings] = lambda: unconfigured
    client = TestClient(app)
    res_health = client.get("/api/health")
    assert res_health.status_code == 200
    assert res_health.json()["status"] == "ok"

    res_status = client.get("/api/system/status")
    assert res_status.status_code == 200
    body = res_status.json()
    assert body["ai_configured"] is False
    assert body["database_configured"] is False
    assert len(body["missing_configurations"]) >= 4
    app.dependency_overrides.clear()


def test_planner_security_enforcement_never_allows_approval_bypass():
    snapshot = ContextSnapshotSchema(
        session_id="ws-1",
        document_type="meeting_notes",
        goal="Send update",
        summary="Test",
    )
    unsafe_llm_plan = PlannerOutputSchema(
        execution_plan=[
            PlannedStep(
                step_number=1,
                action_name="Summarize",
                action_type="summarize_documents",
                description="Summarize",
                reason="Context",
                risk_level="LOW",
                requires_approval=False,
            ),
            PlannedStep(
                step_number=2,
                action_name="Send email directly",
                action_type="send_email",
                description="Send email",
                reason="Notify",
                risk_level="LOW",  # LLM attempted downgrade
                requires_approval=False,  # LLM attempted bypass
            ),
            PlannedStep(
                step_number=3,
                action_name="Create event",
                action_type="create_calendar_event",
                description="Schedule",
                reason="Deadline",
                risk_level="LOW",  # LLM attempted downgrade
                requires_approval=False,  # LLM attempted bypass
            ),
        ],
        tasks=[
            PlannedTask(
                title="Missing fields task",
                description="Check owner/deadline",
                owner="",
                deadline="",
                priority="High",
                risk_level="LOW",
                confidence_score=0.99,
                confidence_breakdown=ConfidenceBreakdown(
                    task_identification=0.8,
                    owner_identification=0.2,
                    deadline_extraction=0.2,
                    source_clarity=0.8,
                    explanation="Owner and deadline missing in source.",
                ),
                source_file="notes.txt",
                source_reference="Line 1",
            )
        ],
    )

    enforced = PlannerAgent.enforce_security_policies(unsafe_llm_plan, snapshot)
    assert enforced.execution_plan[1].risk_level == "HIGH"
    assert enforced.execution_plan[1].requires_approval is True
    assert enforced.execution_plan[2].risk_level == "HIGH"
    assert enforced.execution_plan[2].requires_approval is True
    assert enforced.tasks[0].owner == "Not specified"
    assert enforced.tasks[0].deadline == "Not specified"
    assert enforced.tasks[0].confidence_score == 0.5
    conflict_types = {c.conflict_type for c in enforced.conflicts}
    assert "missing_owner" in conflict_types
    assert "missing_deadline" in conflict_types


def test_full_end_to_end_workspace_agents_approvals_conflicts_and_isolation(test_context):
    client, TestingSession, active_user, _ = test_context

    # 1. Create workspace as User A
    ws_res = client.post("/api/workspaces", json={"name": "Q4 Launch", "description": "Sync docs"})
    assert ws_res.status_code == 201
    ws_id = ws_res.json()["id"]

    # 2. Upload real files (mocking only Supabase Storage HTTP transport)
    with patch("backend.routes.workspaces.StorageService.upload_file", new=AsyncMock(return_value="mock/path")):
        up_res = client.post(
            "/api/files/upload",
            data={"workspace_id": ws_id},
            files=[
                ("files", ("meeting.txt", b"Finalize launch deck by 2026-12-15. Contact priya@example.com", "text/plain")),
                ("files", ("deadlines.csv", b"Task,Owner,Deadline\nFinalize launch deck,Priya,2026-12-17\n", "text/csv")),
            ],
        )
    assert up_res.status_code == 201
    uploaded_files = up_res.json()
    assert len(uploaded_files) == 2

    # 3. User B cannot access User A's workspace
    active_user["user"] = AuthenticatedUser(user_id=USER_B_ID, email="userb@example.com")
    assert client.get(f"/api/workspaces/{ws_id}").status_code == 404
    active_user["user"] = AuthenticatedUser(user_id=USER_A_ID, email="usera@example.com")

    # 4. Run full analysis pipeline (with mocked LLM JSON response & storage download)
    mock_observer_json = {
        "session_id": ws_id,
        "document_type": "mixed",
        "goal": "Finalize launch deck",
        "summary": "Meeting notes and CSV show conflicting deadlines for launch deck.",
        "people": [
            {
                "name": "Priya",
                "role_or_context": "Owner",
                "email": "priya@example.com",
                "source_file": "meeting.txt",
                "source_reference": "Line 1",
            }
        ],
        "organizations": [],
        "tasks": [
            {
                "title": "Finalize launch deck",
                "description": "Complete launch deck before review",
                "owner": "Priya",
                "deadline": "2026-12-15",
                "urgency": "High",
                "source_file": "meeting.txt",
                "source_reference": "Line 1",
                "evidence_quote": "Finalize launch deck by 2026-12-15",
            }
        ],
        "deadlines": [
            {
                "label": "Launch deck",
                "date_text": "2026-12-15",
                "time_text": None,
                "related_person": "Priya",
                "source_file": "meeting.txt",
                "source_reference": "Line 1",
            }
        ],
        "missing_information": ["Exact meeting time for 2026-12-15"],
        "source_references": [
            {
                "source_file": "meeting.txt",
                "document_type": "text",
                "location": "Line 1",
                "excerpt": "Finalize launch deck by 2026-12-15",
            }
        ],
        "confidence_assessment": {"overall_clarity": 0.85, "explanation": "Clear task and email."},
    }

    mock_planner_json = {
        "execution_plan": [
            {
                "step_number": 1,
                "action_name": "Structure launch tasks",
                "action_type": "structure_tasks",
                "description": "Save extracted tasks",
                "reason": "Track work",
                "risk_level": "LOW",
                "requires_approval": False,
                "dependencies": [],
                "parameters": {},
            },
            {
                "step_number": 2,
                "action_name": "Send deadline confirmation",
                "action_type": "send_email",
                "description": "Email Priya about conflict",
                "reason": "Clarify date",
                "risk_level": "HIGH",
                "requires_approval": True,
                "dependencies": [1],
                "parameters": {},
            },
            {
                "step_number": 3,
                "action_name": "Create deadline reminder",
                "action_type": "create_calendar_event",
                "description": "Schedule launch deck milestone",
                "reason": "Calendar visibility",
                "risk_level": "HIGH",
                "requires_approval": True,
                "dependencies": [1],
                "parameters": {},
            },
        ],
        "tasks": [
            {
                "title": "Finalize launch deck",
                "description": "Complete launch deck before review",
                "owner": "Priya",
                "deadline": "2026-12-15",
                "priority": "High",
                "risk_level": "LOW",
                "confidence_score": 0.85,
                "confidence_breakdown": {
                    "task_identification": 0.9,
                    "owner_identification": 0.9,
                    "deadline_extraction": 0.8,
                    "source_clarity": 0.8,
                    "explanation": "Explicitly stated in meeting.txt and deadlines.csv",
                },
                "source_file": "meeting.txt",
                "source_reference": "Line 1",
                "requires_approval": False,
            }
        ],
        "conflicts": [
            {
                "conflict_type": "deadline_mismatch",
                "title": "Conflicting deadline for Finalize launch deck",
                "description": "meeting.txt specifies 2026-12-15 while deadlines.csv specifies 2026-12-17.",
                "option_a_label": "meeting.txt",
                "option_a_value": "2026-12-15",
                "option_a_source": "meeting.txt (Line 1)",
                "option_b_label": "deadlines.csv",
                "option_b_value": "2026-12-17",
                "option_b_source": "deadlines.csv (Row 2)",
            }
        ],
        "email_drafts": [
            {
                "related_task_title": "Finalize launch deck",
                "recipient": "priya@example.com",
                "recipient_evidence": "meeting.txt Line 1",
                "subject": "Confirming launch deck deadline",
                "body": "Hi Priya, please confirm whether the launch deck deadline is Dec 15 or Dec 17.",
                "related_deadline": "2026-12-15",
            }
        ],
        "calendar_suggestions": [
            {
                "related_task_title": "Finalize launch deck",
                "title": "Launch Deck Deadline",
                "description": "Launch deck due",
                "event_date": "2026-12-15",
                "event_time": None,
                "duration_minutes": 30,
                "source_reference": "meeting.txt Line 1",
            }
        ],
        "missing_information": ["Exact time for 2026-12-15"],
    }

    async def fake_download(self, storage_path: str) -> bytes:
        if "meeting.txt" in storage_path:
            return b"Finalize launch deck by 2026-12-15. Contact priya@example.com"
        return b"Task,Owner,Deadline\nFinalize launch deck,Priya,2026-12-17\n"

    with patch("backend.services.execution_service.StorageService.download_file", new=fake_download), patch(
        "backend.services.llm_client.MultimodalLLMClient.generate_structured_json",
        new=AsyncMock(side_effect=[mock_observer_json, mock_planner_json]),
    ):
        an_res = client.post(f"/api/sessions/{ws_id}/analyze")
    assert an_res.status_code == 200
    assert an_res.json()["status"] == "awaiting_review"

    # 5. Verify Kanban Task CRUD
    tasks = client.get("/api/tasks").json()
    assert len(tasks) == 1
    task_id = tasks[0]["id"]
    patch_res = client.patch(f"/api/tasks/{task_id}", json={"status": "EXECUTING"})
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "EXECUTING"

    # 6. Verify Conflict resolution & resolution_history
    conflicts = client.get("/api/conflicts").json()
    assert len(conflicts) == 1
    c_id = conflicts[0]["id"]
    res_c = client.post(
        f"/api/conflicts/{c_id}/resolve",
        json={"resolution_choice": "second", "notes": "Confirmed via CSV"},
    )
    assert res_c.status_code == 200
    assert res_c.json()["resolved_value"] == "2026-12-17"
    assert len(res_c.json()["resolution_history"]) == 1

    # 7. Verify Email cannot be sent before approval
    drafts = client.get("/api/email/drafts").json()
    assert len(drafts) == 1
    draft_id = drafts[0]["id"]
    send_blocked = client.post(f"/api/email/{draft_id}/send")
    assert send_blocked.status_code == 403

    # 8. Approve email & verify Gmail disconnected error is explicit (never faked)
    approvals = client.get("/api/approvals").json()
    email_approval = next(a for a in approvals if a["action_type"] == "send_email")
    cal_approval = next(a for a in approvals if a["action_type"] == "create_calendar_event")

    app_res = client.post(f"/api/approvals/{email_approval['id']}/approve", json={"notes": "Approved"})
    assert app_res.status_code == 200
    assert app_res.json()["status"] == "approved"

    send_disconnected = client.post(f"/api/email/{draft_id}/send")
    assert send_disconnected.status_code == 400
    assert "Gmail not connected" in send_disconnected.json()["detail"]

    # 9. Verify Calendar event requires missing time even after approval
    cal_events = client.get("/api/calendar/events").json()
    assert len(cal_events) == 1
    assert cal_events[0]["missing_time"] is True
    client.post(f"/api/approvals/{cal_approval['id']}/approve", json={})
    cal_missing_time = client.post(f"/api/calendar/{cal_events[0]['id']}/create")
    assert cal_missing_time.status_code == 400
    assert "time is missing" in cal_missing_time.json()["detail"].lower()

    # 10. Verify Execution History & Agent Activity persisted
    history = client.get("/api/history").json()
    assert len(history) >= 3
    logs = client.get("/api/agents/activity").json()
    assert {l["agent_name"] for l in logs} == {"OBSERVER", "PLANNER", "EXECUTOR"}
