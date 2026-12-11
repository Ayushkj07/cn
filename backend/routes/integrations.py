from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from backend.agents.executor import make_idempotency_key
from backend.core.config import Settings, get_settings
from backend.core.security import AuthenticatedUser, get_current_user
from backend.database.models import (
    Approval,
    CalendarEvent,
    EmailDraft,
    Integration,
    Profile,
    Workspace,
)
from backend.database.session import get_db
from backend.integrations.calendar import create_approved_calendar_event, list_user_calendars
from backend.integrations.gmail import send_approved_email
from backend.integrations.google_oauth import (
    build_google_authorize_url,
    exchange_code_and_store_tokens,
    verify_signed_oauth_state,
)
from backend.schemas.models import (
    CalendarEventResponse,
    CalendarEventUpdate,
    CalendarPreviewRequest,
    EmailDraftCreate,
    EmailDraftResponse,
    EmailDraftUpdate,
    IntegrationStatusResponse,
    SystemStatusResponse,
)

router = APIRouter(tags=["Email, Calendar, Integrations & Settings"])


class GoogleConnectRequest(BaseModel):
    provider: str = "google_all"  # "gmail", "google_calendar", or "google_all"


class ProfileUpdateRequest(BaseModel):
    full_name: Optional[str] = None
    default_timezone: Optional[str] = None


@router.get("/api/system/status", response_model=SystemStatusResponse)
def get_system_status(settings: Settings = Depends(get_settings)):
    missing: List[str] = []
    if not settings.is_database_configured:
        missing.append("DATABASE_URL (Supabase PostgreSQL connection string)")
    if not settings.is_supabase_auth_configured:
        missing.append("SUPABASE_URL / SUPABASE_ANON_KEY / SUPABASE_JWT_SECRET")
    if not settings.is_supabase_storage_configured:
        missing.append("SUPABASE_SERVICE_ROLE_KEY (for Supabase Storage)")
    if not settings.is_ai_configured:
        missing.append(
            "GEMINI_API_KEY" if settings.AI_PROVIDER.lower() == "gemini" else "OPENAI_API_KEY"
        )
    if not settings.is_google_oauth_configured:
        missing.append("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET (for Gmail & Calendar OAuth)")

    model_name = settings.OPENAI_MODEL if settings.AI_PROVIDER.lower() == "openai" else settings.GEMINI_MODEL
    return SystemStatusResponse(
        app_env=settings.APP_ENV,
        database_configured=settings.is_database_configured,
        supabase_auth_configured=settings.is_supabase_auth_configured,
        supabase_storage_configured=settings.is_supabase_storage_configured,
        ai_configured=settings.is_ai_configured,
        ai_provider=settings.AI_PROVIDER,
        ai_model=model_name,
        google_oauth_configured=settings.is_google_oauth_configured,
        missing_configurations=missing,
    )


# ==================================================
# EMAIL DRAFTS & GMAIL SEND
# ==================================================
@router.get("/api/email/drafts", response_model=List[EmailDraftResponse])
def list_email_drafts(
    workspace_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    query = db.query(EmailDraft).filter(EmailDraft.user_id == current_user.user_id)
    if workspace_id:
        query = query.filter(EmailDraft.workspace_id == workspace_id)
    return query.order_by(EmailDraft.created_at.desc()).all()


@router.post("/api/email/draft", response_model=EmailDraftResponse, status_code=status.HTTP_201_CREATED)
def create_email_draft(
    payload: EmailDraftCreate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == payload.workspace_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    draft = EmailDraft(
        workspace_id=payload.workspace_id,
        user_id=current_user.user_id,
        task_id=payload.task_id,
        recipient=payload.recipient or "Not specified",
        recipient_evidence=payload.recipient_evidence or "Manual draft",
        subject=payload.subject,
        body=payload.body,
        related_deadline=payload.related_deadline or "Not specified",
        status="draft",
    )
    db.add(draft)
    db.flush()

    approval = Approval(
        workspace_id=ws.id,
        user_id=current_user.user_id,
        action_name=f"Send email: {draft.subject}",
        action_type="send_email",
        action_description=f"Send email to {draft.recipient} regarding '{draft.subject}'.",
        requesting_agent="EXECUTOR",
        reason="External email communication requires explicit human approval before sending.",
        risk_level="HIGH",
        related_files=[],
        expected_outcome=f"Email sent via Gmail to {draft.recipient}",
        payload={"email_draft_id": str(draft.id), "recipient": draft.recipient, "subject": draft.subject},
        previous_status="pending",
        status="pending",
    )
    db.add(approval)
    db.flush()
    draft.approval_id = approval.id
    db.commit()
    db.refresh(draft)
    return draft


@router.patch("/api/email/{draft_id}", response_model=EmailDraftResponse)
def update_email_draft(
    draft_id: uuid.UUID,
    payload: EmailDraftUpdate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    draft = (
        db.query(EmailDraft)
        .filter(EmailDraft.id == draft_id, EmailDraft.user_id == current_user.user_id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found.")
    if draft.status == "sent":
        raise HTTPException(status_code=409, detail="Sent emails cannot be modified.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(draft, field, val)
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/api/email/{draft_id}/send", response_model=EmailDraftResponse)
async def send_email_endpoint(
    draft_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    draft = (
        db.query(EmailDraft)
        .filter(EmailDraft.id == draft_id, EmailDraft.user_id == current_user.user_id)
        .first()
    )
    if not draft:
        raise HTTPException(status_code=404, detail="Email draft not found.")
    return await send_approved_email(db, draft, current_user.user_id, settings)


# ==================================================
# GOOGLE CALENDAR MANAGEMENT
# ==================================================
@router.get("/api/calendar/events", response_model=List[CalendarEventResponse])
def list_calendar_events(
    workspace_id: Optional[uuid.UUID] = None,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    query = db.query(CalendarEvent).filter(CalendarEvent.user_id == current_user.user_id)
    if workspace_id:
        query = query.filter(CalendarEvent.workspace_id == workspace_id)
    return query.order_by(CalendarEvent.created_at.desc()).all()


@router.get("/api/calendar/calendars")
async def get_google_calendars(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    return await list_user_calendars(db, current_user.user_id, settings)


@router.post("/api/calendar/preview", response_model=CalendarEventResponse, status_code=status.HTTP_201_CREATED)
def preview_calendar_event(
    payload: CalendarPreviewRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    ws = (
        db.query(Workspace)
        .filter(Workspace.id == payload.workspace_id, Workspace.user_id == current_user.user_id)
        .first()
    )
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found.")

    missing_time = not bool(payload.event_time and payload.event_time.strip())
    fingerprint = make_idempotency_key(
        str(current_user.user_id),
        payload.title.strip().lower(),
        payload.event_date.strip().lower(),
        (payload.event_time or "").strip().lower(),
    )

    cal = CalendarEvent(
        workspace_id=ws.id,
        user_id=current_user.user_id,
        task_id=payload.task_id,
        title=payload.title,
        description=payload.description,
        event_date=payload.event_date,
        event_time=payload.event_time if not missing_time else None,
        timezone=payload.timezone,
        duration_minutes=payload.duration_minutes,
        calendar_id=payload.calendar_id,
        missing_time=missing_time,
        dedupe_fingerprint=fingerprint,
        status="suggested",
    )
    db.add(cal)
    db.flush()

    approval = Approval(
        workspace_id=ws.id,
        user_id=current_user.user_id,
        action_name=f"Create calendar event: {cal.title}",
        action_type="create_calendar_event",
        action_description=f"Create event '{cal.title}' on {cal.event_date}.",
        requesting_agent="EXECUTOR",
        reason="Creating an external calendar event requires explicit human approval.",
        risk_level="HIGH",
        related_files=[],
        expected_outcome=f"Google Calendar event created on {cal.event_date}",
        payload={"calendar_event_id": str(cal.id), "missing_time": missing_time},
        previous_status="pending",
        status="pending",
    )
    db.add(approval)
    db.flush()
    cal.approval_id = approval.id
    db.commit()
    db.refresh(cal)
    return cal


@router.patch("/api/calendar/{event_id}", response_model=CalendarEventResponse)
def update_calendar_event(
    event_id: uuid.UUID,
    payload: CalendarEventUpdate,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    cal = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.id == event_id, CalendarEvent.user_id == current_user.user_id)
        .first()
    )
    if not cal:
        raise HTTPException(status_code=404, detail="Calendar event not found.")
    if cal.status == "created":
        raise HTTPException(status_code=409, detail="Already-created calendar events cannot be edited here.")

    for field, val in payload.model_dump(exclude_unset=True).items():
        setattr(cal, field, val)

    cal.missing_time = not bool(cal.event_time and cal.event_time.strip())
    cal.dedupe_fingerprint = make_idempotency_key(
        str(current_user.user_id),
        cal.title.strip().lower(),
        cal.event_date.strip().lower(),
        (cal.event_time or "").strip().lower(),
    )
    db.commit()
    db.refresh(cal)
    return cal


@router.post("/api/calendar/{event_id}/create", response_model=CalendarEventResponse)
async def create_calendar_event_endpoint(
    event_id: uuid.UUID,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    cal = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.id == event_id, CalendarEvent.user_id == current_user.user_id)
        .first()
    )
    if not cal:
        raise HTTPException(status_code=404, detail="Calendar event not found.")
    return await create_approved_calendar_event(db, cal, current_user.user_id, settings)


# ==================================================
# INTEGRATIONS & GOOGLE OAUTH 2.0
# ==================================================
@router.get("/api/integrations", response_model=List[IntegrationStatusResponse])
def list_integrations(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    records = db.query(Integration).filter(Integration.user_id == current_user.user_id).all()
    by_provider = {r.provider: r for r in records}
    results: List[IntegrationStatusResponse] = []
    for provider in ("gmail", "google_calendar"):
        rec = by_provider.get(provider)
        if rec:
            results.append(
                IntegrationStatusResponse(
                    provider=provider,
                    status=rec.status,
                    account_email=rec.account_email,
                    scopes=rec.scopes or [],
                    last_error=rec.last_error,
                    oauth_configured=settings.is_google_oauth_configured,
                    updated_at=rec.updated_at,
                )
            )
        else:
            results.append(
                IntegrationStatusResponse(
                    provider=provider,
                    status="disconnected",
                    account_email=None,
                    scopes=[],
                    last_error=None,
                    oauth_configured=settings.is_google_oauth_configured,
                )
            )
    return results


@router.post("/api/integrations/google/connect")
def connect_google_integration(
    payload: GoogleConnectRequest = GoogleConnectRequest(),
    current_user: AuthenticatedUser = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
):
    auth_url = build_google_authorize_url(current_user.user_id, payload.provider, settings)
    return {"authorization_url": auth_url, "provider": payload.provider}


@router.get("/api/integrations/google/callback")
async def google_oauth_callback(
    code: Optional[str] = Query(default=None),
    state: Optional[str] = Query(default=None),
    error: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    frontend_redirect = f"{settings.APP_BASE_URL.rstrip('/')}/integrations"
    if error:
        return RedirectResponse(url=f"{frontend_redirect}?oauth_error={error}")
    if not code or not state:
        return RedirectResponse(url=f"{frontend_redirect}?oauth_error=missing_code_or_state")

    user_id, provider = verify_signed_oauth_state(state, settings)
    await exchange_code_and_store_tokens(db, code, user_id, provider, settings)
    return RedirectResponse(url=f"{frontend_redirect}?connected={provider}")


@router.post("/api/integrations/{provider}/disconnect")
def disconnect_integration(
    provider: str,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    if provider not in ("gmail", "google_calendar"):
        raise HTTPException(status_code=400, detail="Invalid integration provider.")
    rec = (
        db.query(Integration)
        .filter(Integration.user_id == current_user.user_id, Integration.provider == provider)
        .first()
    )
    if rec:
        rec.status = "disconnected"
        rec.encrypted_access_token = None
        rec.encrypted_refresh_token = None
        rec.token_expires_at = None
        rec.last_error = None
        db.commit()
    return {"provider": provider, "status": "disconnected"}


# ==================================================
# USER PROFILE / SETTINGS
# ==================================================
@router.get("/api/profile")
def get_profile(
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    profile = db.query(Profile).filter(Profile.id == current_user.user_id).first()
    if not profile:
        profile = Profile(
            id=current_user.user_id,
            email=current_user.email or f"{current_user.user_id}@unknown.local",
            full_name="",
            default_timezone="UTC",
        )
        db.add(profile)
        db.commit()
        db.refresh(profile)
    return {
        "id": str(profile.id),
        "email": profile.email,
        "full_name": profile.full_name,
        "default_timezone": profile.default_timezone,
        "updated_at": profile.updated_at,
    }


@router.patch("/api/profile")
def update_profile(
    payload: ProfileUpdateRequest,
    db: Session = Depends(get_db),
    current_user: AuthenticatedUser = Depends(get_current_user),
):
    profile = db.query(Profile).filter(Profile.id == current_user.user_id).first()
    if not profile:
        profile = Profile(
            id=current_user.user_id,
            email=current_user.email or f"{current_user.user_id}@unknown.local",
        )
        db.add(profile)
    if payload.full_name is not None:
        profile.full_name = payload.full_name.strip()
    if payload.default_timezone is not None:
        profile.default_timezone = payload.default_timezone.strip()
    db.commit()
    db.refresh(profile)
    return {
        "id": str(profile.id),
        "email": profile.email,
        "full_name": profile.full_name,
        "default_timezone": profile.default_timezone,
        "updated_at": profile.updated_at,
    }
