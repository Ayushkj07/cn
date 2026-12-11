import hashlib
import hmac
import json
import time
import urllib.parse
import uuid
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import httpx
from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from backend.core.config import Settings
from backend.core.security import decrypt_token, encrypt_token
from backend.database.models import Integration

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://www.googleapis.com/oauth2/v2/userinfo"

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/userinfo.email",
]

CALENDAR_SCOPES = [
    "https://www.googleapis.com/auth/calendar.events",
    "https://www.googleapis.com/auth/calendar.readonly",
    "https://www.googleapis.com/auth/userinfo.email",
]


def _state_signing_key(settings: Settings) -> bytes:
    secret = settings.TOKEN_ENCRYPTION_KEY or settings.SUPABASE_JWT_SECRET or settings.GOOGLE_CLIENT_SECRET
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OAuth state signing requires TOKEN_ENCRYPTION_KEY or GOOGLE_CLIENT_SECRET.",
        )
    return secret.encode("utf-8")


def create_signed_oauth_state(user_id: uuid.UUID, provider: str, settings: Settings) -> str:
    payload = json.dumps(
        {"uid": str(user_id), "provider": provider, "ts": int(time.time())},
        separators=(",", ":"),
    ).encode("utf-8")
    sig = hmac.new(_state_signing_key(settings), payload, hashlib.sha256).hexdigest()
    return urllib.parse.quote(payload.decode("utf-8")) + "." + sig


def verify_signed_oauth_state(state: str, settings: Settings, max_age_seconds: int = 600) -> Tuple[uuid.UUID, str]:
    try:
        encoded_payload, sig = state.rsplit(".", 1)
        payload_str = urllib.parse.unquote(encoded_payload)
        expected_sig = hmac.new(
            _state_signing_key(settings), payload_str.encode("utf-8"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(sig, expected_sig):
            raise ValueError("Invalid OAuth state signature.")
        data = json.loads(payload_str)
        if int(time.time()) - int(data["ts"]) > max_age_seconds:
            raise ValueError("OAuth state token expired.")
        return uuid.UUID(data["uid"]), data["provider"]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid or expired OAuth state: {exc}",
        ) from exc


def build_google_authorize_url(
    user_id: uuid.UUID,
    provider: str,
    settings: Settings,
) -> str:
    if not settings.is_google_oauth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Google OAuth 2.0 is not configured. "
                "Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in backend .env."
            ),
        )

    if provider == "gmail":
        scopes = GMAIL_SCOPES
    elif provider == "google_calendar":
        scopes = CALENDAR_SCOPES
    elif provider == "google_all":
        scopes = sorted(set(GMAIL_SCOPES + CALENDAR_SCOPES))
    else:
        raise HTTPException(status_code=400, detail=f"Unknown Google provider '{provider}'.")

    state = create_signed_oauth_state(user_id, provider, settings)
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": " ".join(scopes),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": state,
    }
    return f"{GOOGLE_AUTH_URL}?{urllib.parse.urlencode(params)}"


async def exchange_code_and_store_tokens(
    db: Session,
    code: str,
    user_id: uuid.UUID,
    provider: str,
    settings: Settings,
) -> List[Integration]:
    if not settings.is_google_oauth_configured:
        raise HTTPException(status_code=503, detail="Google OAuth 2.0 is not configured.")

    token_data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        token_resp = await client.post(GOOGLE_TOKEN_URL, data=token_data)
        if token_resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Google OAuth token exchange failed ({token_resp.status_code}): {token_resp.text}",
            )
        tokens = token_resp.json()
        access_token = tokens["access_token"]
        refresh_token = tokens.get("refresh_token")
        expires_in = int(tokens.get("expires_in", 3600))
        granted_scopes = tokens.get("scope", "").split()

        # Fetch connected account email
        user_resp = await client.get(
            GOOGLE_USERINFO_URL,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        account_email = user_resp.json().get("email") if user_resp.status_code == 200 else None

    encrypted_access = encrypt_token(access_token, settings)
    encrypted_refresh = encrypt_token(refresh_token, settings) if refresh_token else None
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)

    target_providers = (
        ["gmail", "google_calendar"] if provider == "google_all" else [provider]
    )
    updated: List[Integration] = []
    for prov in target_providers:
        record = (
            db.query(Integration)
            .filter(Integration.user_id == user_id, Integration.provider == prov)
            .first()
        )
        if not record:
            record = Integration(user_id=user_id, provider=prov)
            db.add(record)
        record.status = "connected"
        record.account_email = account_email
        record.scopes = granted_scopes
        record.encrypted_access_token = encrypted_access
        if encrypted_refresh:
            record.encrypted_refresh_token = encrypted_refresh
        record.token_expires_at = expires_at
        record.last_error = None
        updated.append(record)

    db.commit()
    for rec in updated:
        db.refresh(rec)
    return updated


async def get_valid_google_access_token(
    db: Session,
    user_id: uuid.UUID,
    provider: str,
    settings: Settings,
) -> Tuple[str, Integration]:
    record = (
        db.query(Integration)
        .filter(Integration.user_id == user_id, Integration.provider == provider)
        .first()
    )
    if not record or record.status != "connected" or not record.encrypted_access_token:
        label = "Gmail" if provider == "gmail" else "Google Calendar"
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{label} not connected. Please connect your Google account in Integrations.",
        )

    now = datetime.now(timezone.utc)
    expires_at = record.token_expires_at
    if expires_at and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)

    # Refresh if expired or within 60 seconds of expiry
    if expires_at and expires_at <= now + timedelta(seconds=60):
        if not record.encrypted_refresh_token:
            record.status = "expired"
            record.last_error = "Access token expired and no refresh token is stored. Please reconnect."
            db.commit()
            raise HTTPException(status_code=401, detail=record.last_error)

        refresh_token = decrypt_token(record.encrypted_refresh_token, settings)
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "client_id": settings.GOOGLE_CLIENT_ID,
                    "client_secret": settings.GOOGLE_CLIENT_SECRET,
                    "refresh_token": refresh_token,
                    "grant_type": "refresh_token",
                },
            )
        if resp.status_code != 200:
            record.status = "error"
            record.last_error = f"Token refresh failed ({resp.status_code}): {resp.text}"
            db.commit()
            raise HTTPException(status_code=401, detail=record.last_error)

        new_tokens = resp.json()
        new_access = new_tokens["access_token"]
        record.encrypted_access_token = encrypt_token(new_access, settings)
        record.token_expires_at = now + timedelta(seconds=int(new_tokens.get("expires_in", 3600)))
        record.last_error = None
        db.commit()
        return new_access, record

    return decrypt_token(record.encrypted_access_token, settings), record
