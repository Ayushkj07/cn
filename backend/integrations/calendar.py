from datetime import datetime, timedelta
from typing import Any, Dict, List
import uuid

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.database.models import Approval, CalendarEvent, Execution
from backend.integrations.google_oauth import get_valid_google_access_token

GOOGLE_CALENDAR_API = "https://www.googleapis.com/calendar/v3"


async def list_user_calendars(
    db: Session,
    user_id: uuid.UUID,
    settings: Settings,
) -> List[Dict[str, Any]]:
    access_token, _ = await get_valid_google_access_token(db, user_id, "google_calendar", settings)
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(
            f"{GOOGLE_CALENDAR_API}/users/me/calendarList",
            headers={"Authorization": f"Bearer {access_token}"},
        )
    if resp.status_code != 200:
        raise HTTPException(
            status_code=502,
            detail=f"Google Calendar API error ({resp.status_code}): {resp.text}",
        )
    items = resp.json().get("items", [])
    return [
        {
            "id": item["id"],
            "summary": item.get("summary", item["id"]),
            "primary": bool(item.get("primary", False)),
            "timeZone": item.get("timeZone", "UTC"),
        }
        for item in items
    ]


def _build_start_end_iso(event_date: str, event_time: str, duration_minutes: int) -> tuple[str, str]:
    """Parse YYYY-MM-DD and HH:MM (or HH:MM:SS) into RFC3339-compatible local datetime strings."""
    cleaned_date = event_date.strip()
    cleaned_time = event_time.strip()
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %I:%M %p"):
        try:
            start_dt = datetime.strptime(f"{cleaned_date} {cleaned_time}", fmt)
            end_dt = start_dt + timedelta(minutes=duration_minutes)
            return start_dt.strftime("%Y-%m-%dT%H:%M:%S"), end_dt.strftime("%Y-%m-%dT%H:%M:%S")
        except ValueError:
            continue
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=(
            f"Event date '{event_date}' and time '{event_time}' must be formatted as "
            "YYYY-MM-DD and HH:MM (24-hour, e.g. 14:00) before creating the calendar event."
        ),
    )


async def create_approved_calendar_event(
    db: Session,
    event: CalendarEvent,
    user_id: uuid.UUID,
    settings: Settings,
) -> CalendarEvent:
    """
    Create a Google Calendar event ONLY after explicit approval, when time is specified,
    and after checking duplicate fingerprints.
    """
    if event.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this calendar event.")

    if event.status == "created":
        raise HTTPException(status_code=409, detail="This calendar event has already been created.")

    # Duplicate event protection
    duplicate = (
        db.query(CalendarEvent)
        .filter(
            CalendarEvent.user_id == user_id,
            CalendarEvent.dedupe_fingerprint == event.dedupe_fingerprint,
            CalendarEvent.status == "created",
            CalendarEvent.id != event.id,
        )
        .first()
    )
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate calendar event prevented: '{duplicate.title}' on {duplicate.event_date} already exists.",
        )

    # Approval check
    if not event.approval_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Calendar event cannot be created without an associated human approval record.",
        )
    approval = (
        db.query(Approval)
        .filter(Approval.id == event.approval_id, Approval.user_id == user_id)
        .first()
    )
    if not approval or approval.status not in ("approved", "executed"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit human approval is required before creating a Google Calendar event.",
        )

    # Missing time check (never invent a time!)
    if event.missing_time or not event.event_time or not event.event_time.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Event time is missing. Please provide a specific time before creating the calendar event.",
        )

    start_iso, end_iso = _build_start_end_iso(event.event_date, event.event_time, event.duration_minutes)

    access_token, _ = await get_valid_google_access_token(db, user_id, "google_calendar", settings)
    payload = {
        "summary": event.title,
        "description": event.description or "",
        "start": {"dateTime": start_iso, "timeZone": event.timezone or "UTC"},
        "end": {"dateTime": end_iso, "timeZone": event.timezone or "UTC"},
    }

    calendar_id = event.calendar_id or "primary"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                f"{GOOGLE_CALENDAR_API}/calendars/{calendar_id}/events",
                headers={"Authorization": f"Bearer {access_token}"},
                json=payload,
            )
    except httpx.HTTPError as exc:
        event.status = "failed"
        event.api_error = f"Network error contacting Google Calendar API: {exc}"
        db.commit()
        raise HTTPException(status_code=502, detail=event.api_error) from exc

    if resp.status_code not in (200, 201):
        event.status = "failed"
        event.api_error = f"Google Calendar API error ({resp.status_code}): {resp.text}"
        execution = (
            db.query(Execution)
            .filter(Execution.approval_id == approval.id, Execution.user_id == user_id)
            .first()
        )
        if execution:
            execution.status = "Failed"
            execution.error_details = event.api_error
            execution.is_retryable = True
        db.commit()
        raise HTTPException(status_code=502, detail=event.api_error)

    data = resp.json()
    event.status = "created"
    event.google_event_id = data.get("id")
    event.google_html_link = data.get("htmlLink")
    event.api_error = None

    approval.previous_status = approval.status
    approval.status = "executed"

    execution = (
        db.query(Execution)
        .filter(Execution.approval_id == approval.id, Execution.user_id == user_id)
        .first()
    )
    if execution:
        execution.status = "Completed"
        execution.approval_status = "approved"
        execution.error_details = None
        execution.result = {
            "google_event_id": event.google_event_id,
            "html_link": event.google_html_link,
            "title": event.title,
        }

    db.commit()
    db.refresh(event)
    return event
