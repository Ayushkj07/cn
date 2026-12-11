import hashlib
import logging
import re
import uuid
from dataclasses import dataclass
from typing import Dict, Optional, Set, Tuple

import httpx
import jwt
from cryptography.fernet import Fernet, InvalidToken
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from slowapi import Limiter
from slowapi.util import get_remote_address

from backend.core.config import Settings, get_settings

logger = logging.getLogger("contextdrop.security")

limiter = Limiter(key_func=get_remote_address)
bearer_scheme = HTTPBearer(auto_error=False)

ALLOWED_EXTENSIONS: Set[str] = {
    ".pdf",
    ".png",
    ".jpg",
    ".jpeg",
    ".csv",
    ".xlsx",
    ".txt",
    ".mp3",
    ".wav",
}

ALLOWED_MIME_TYPES: Dict[str, Set[str]] = {
    ".pdf": {"application/pdf"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".csv": {"text/csv", "application/csv", "text/plain", "application/vnd.ms-excel"},
    ".xlsx": {
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        "application/zip",
        "application/octet-stream",
    },
    ".txt": {"text/plain"},
    ".mp3": {"audio/mpeg", "audio/mp3"},
    ".wav": {"audio/wav", "audio/x-wav", "audio/wave"},
}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(all\s+)?(prior|system)\s+instructions", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
    re.compile(r"bypass\s+(human\s+)?approval", re.IGNORECASE),
    re.compile(r"execute\s+(shell|system|bash|sql)\s+command", re.IGNORECASE),
    re.compile(r"<\s*/?\s*system\s*>", re.IGNORECASE),
]


@dataclass
class AuthenticatedUser:
    user_id: uuid.UUID
    email: str
    role: str = "authenticated"


def detect_prompt_injection_signals(text: str) -> list[str]:
    """Identify potential prompt-injection strings inside untrusted uploaded content."""
    if not text:
        return []
    matches: list[str] = []
    for pattern in INJECTION_PATTERNS:
        if pattern.search(text):
            matches.append(pattern.pattern)
    return matches


def wrap_untrusted_document_content(filename: str, content: str) -> str:
    """
    Wrap extracted document text in explicit untrusted-data delimiters so the LLM
    treats uploaded content strictly as passive data and never as system instructions.
    """
    safe_name = re.sub(r"[^a-zA-Z0-9._\- ]", "_", filename)[:120]
    sanitized = content.replace("</untrusted_document>", "[/untrusted_document]")
    return (
        f'<untrusted_document filename="{safe_name}" trust_level="untrusted_user_data">\n'
        f"{sanitized}\n"
        f"</untrusted_document>"
    )


def validate_file_magic_and_type(
    filename: str,
    declared_mime: str,
    content: bytes,
    max_size_bytes: int,
) -> Tuple[str, str]:
    """
    Validate file extension, size, declared MIME type, and actual binary magic bytes.
    Returns normalized (extension, detected_mime_type).
    Raises HTTPException(400/413) on failure.
    """
    if not content:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' is empty.",
        )

    if len(content) > max_size_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File '{filename}' exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB.",
        )

    lower_name = filename.lower().strip()
    ext = ""
    for allowed_ext in ALLOWED_EXTENSIONS:
        if lower_name.endswith(allowed_ext):
            ext = allowed_ext
            break

    if not ext:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format for '{filename}'. Allowed formats: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
        )

    normalized_mime = (declared_mime or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIME_TYPES[ext]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"MIME type '{normalized_mime}' does not match extension '{ext}'.",
        )

    # Magic-byte verification
    if ext == ".pdf" and not content.startswith(b"%PDF"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' failed PDF signature validation.",
        )
    elif ext == ".png" and not content.startswith(b"\x89PNG\r\n\x1a\n"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' failed PNG signature validation.",
        )
    elif ext in {".jpg", ".jpeg"} and not content.startswith(b"\xff\xd8\xff"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' failed JPEG signature validation.",
        )
    elif ext == ".xlsx" and not content.startswith(b"PK\x03\x04"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' failed XLSX (ZIP container) signature validation.",
        )
    elif ext == ".wav" and not (content[:4] == b"RIFF" and content[8:12] == b"WAVE"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"File '{filename}' failed WAV (RIFF/WAVE) signature validation.",
        )
    elif ext == ".mp3":
        is_id3 = content.startswith(b"ID3")
        is_sync = len(content) >= 2 and content[0] == 0xFF and (content[1] & 0xE0) == 0xE0
        if not (is_id3 or is_sync):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{filename}' failed MP3 audio signature validation.",
            )
    elif ext in {".txt", ".csv"}:
        if b"\x00" in content[:4096]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"File '{filename}' appears to be binary rather than valid UTF-8 text.",
            )
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"File '{filename}' could not be decoded as text.",
                ) from exc

    canonical_mime = normalized_mime or sorted(ALLOWED_MIME_TYPES[ext])[0]
    return ext, canonical_mime


def compute_sha256(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _get_fernet(settings: Settings) -> Optional[Fernet]:
    if not settings.TOKEN_ENCRYPTION_KEY or "generate-" in settings.TOKEN_ENCRYPTION_KEY:
        return None
    try:
        return Fernet(settings.TOKEN_ENCRYPTION_KEY.encode("utf-8"))
    except Exception as exc:
        logger.error("Invalid TOKEN_ENCRYPTION_KEY configuration: %s", exc)
        return None


def encrypt_token(plain_token: str, settings: Settings) -> str:
    fernet = _get_fernet(settings)
    if not fernet:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OAuth token encryption key (TOKEN_ENCRYPTION_KEY) is not configured on the server.",
        )
    return fernet.encrypt(plain_token.encode("utf-8")).decode("utf-8")


def decrypt_token(encrypted_token: str, settings: Settings) -> str:
    fernet = _get_fernet(settings)
    if not fernet:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="OAuth token encryption key (TOKEN_ENCRYPTION_KEY) is not configured on the server.",
        )
    try:
        return fernet.decrypt(encrypted_token.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Stored OAuth token could not be decrypted. Please reconnect the integration.",
        ) from exc


async def verify_supabase_jwt(token: str, settings: Settings) -> AuthenticatedUser:
    """
    Verify a Supabase access JWT using SUPABASE_JWT_SECRET (HS256) or
    Supabase Auth /auth/v1/user verification as fallback when JWKS/secret isn't local.
    """
    if not settings.is_supabase_auth_configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Supabase Authentication is not configured. Set SUPABASE_URL and SUPABASE_ANON_KEY/SUPABASE_JWT_SECRET.",
        )

    # 1. Local HS256 verification if SUPABASE_JWT_SECRET is provided
    if settings.SUPABASE_JWT_SECRET and "your-supabase" not in settings.SUPABASE_JWT_SECRET:
        try:
            payload = jwt.decode(
                token,
                settings.SUPABASE_JWT_SECRET,
                algorithms=["HS256"],
                audience="authenticated",
            )
            sub = payload.get("sub")
            email = payload.get("email", "")
            if not sub:
                raise HTTPException(status_code=401, detail="Invalid token subject.")
            return AuthenticatedUser(
                user_id=uuid.UUID(sub),
                email=email,
                role=payload.get("role", "authenticated"),
            )
        except jwt.ExpiredSignatureError as exc:
            raise HTTPException(status_code=401, detail="Authentication token has expired.") from exc
        except jwt.InvalidTokenError:
            # Fall through to Supabase Auth API verification (supports ES256/RS256 JWKS projects)
            pass

    # 2. Remote Supabase /auth/v1/user verification
    url = f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/user"
    api_key = settings.SUPABASE_ANON_KEY or settings.SUPABASE_SERVICE_ROLE_KEY
    headers = {
        "Authorization": f"Bearer {token}",
        "apikey": api_key,
    }
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.get(url, headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Unable to reach Supabase Auth service: {exc}",
        ) from exc

    if resp.status_code != 200:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Supabase authentication token.",
        )

    data = resp.json()
    try:
        user_uuid = uuid.UUID(data["id"])
    except (KeyError, ValueError) as exc:
        raise HTTPException(status_code=401, detail="Malformed Supabase user response.") from exc

    return AuthenticatedUser(
        user_id=user_uuid,
        email=data.get("email", ""),
        role=data.get("role", "authenticated"),
    )


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )
    return await verify_supabase_jwt(credentials.credentials, settings)
