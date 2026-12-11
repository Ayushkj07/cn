import base64
from datetime import datetime, timezone
from email.message import EmailMessage
import uuid

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.database.models import Approval, EmailDraft, Execution
from backend.integrations.google_oauth import get_valid_google_access_token

GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"


async def send_approved_email(
    db: Session,
    draft: EmailDraft,
    user_id: uuid.UUID,
    settings: Settings,
) -> EmailDraft:
    """
    Send an EmailDraft via Gmail API ONLY after verifying backend approval and recipient validity.
    Never fakes success when Gmail is disconnected or returns an API error.
    """
    if draft.user_id != user_id:
        raise HTTPException(status_code=403, detail="Not authorized to access this email draft.")

    if draft.status == "sent":
        raise HTTPException(status_code=409, detail="This email draft has already been sent.")

    # Backend approval verification
    if not draft.approval_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Email cannot be sent without an associated human approval record.",
        )

    approval = (
        db.query(Approval)
        .filter(Approval.id == draft.approval_id, Approval.user_id == user_id)
        .first()
    )
    if not approval or approval.status not in ("approved", "executed"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Explicit human approval is required before sending an email.",
        )

    if not draft.recipient or draft.recipient.strip().lower() == "not specified" or "@" not in draft.recipient:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A valid recipient email address is required before sending.",
        )

    # Verify Gmail OAuth token (raises 400 "Gmail not connected..." if disconnected)
    access_token, integration = await get_valid_google_access_token(db, user_id, "gmail", settings)

    msg = EmailMessage()
    msg["To"] = draft.recipient.strip()
    if integration.account_email:
        msg["From"] = integration.account_email
    msg["Subject"] = draft.subject
    msg.set_content(draft.body)

    raw_bytes = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")

    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                GMAIL_SEND_URL,
                headers={"Authorization": f"Bearer {access_token}"},
                json={"raw": raw_bytes},
            )
    except httpx.HTTPError as exc:
        draft.status = "failed"
        draft.send_error = f"Network error contacting Gmail API: {exc}"
        db.commit()
        raise HTTPException(status_code=502, detail=draft.send_error) from exc

    if resp.status_code not in (200, 201):
        draft.status = "failed"
        draft.send_error = f"Gmail API error ({resp.status_code}): {resp.text}"
        execution = (
            db.query(Execution)
            .filter(Execution.approval_id == approval.id, Execution.user_id == user_id)
            .first()
        )
        if execution:
            execution.status = "Failed"
            execution.error_details = draft.send_error
            execution.is_retryable = True
        db.commit()
        raise HTTPException(status_code=502, detail=draft.send_error)

    payload = resp.json()
    draft.status = "sent"
    draft.gmail_message_id = payload.get("id")
    draft.send_error = None
    draft.sent_at = datetime.now(timezone.utc)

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
            "gmail_message_id": draft.gmail_message_id,
            "recipient": draft.recipient,
            "subject": draft.subject,
        }

    db.commit()
    db.refresh(draft)
    return draft
