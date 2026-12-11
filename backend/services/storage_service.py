import re
import uuid
from typing import Optional

import httpx
from fastapi import HTTPException, status

from backend.core.config import Settings


class StorageService:
    """Handles secure object storage via Supabase Storage REST API."""

    def __init__(self, settings: Settings):
        self.settings = settings

    def _ensure_configured(self) -> None:
        if not self.settings.is_supabase_storage_configured:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Supabase Storage is not configured. "
                    "Set SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in your backend .env file."
                ),
            )

    @staticmethod
    def build_storage_path(user_id: uuid.UUID, workspace_id: uuid.UUID, filename: str) -> str:
        safe_name = re.sub(r"[^a-zA-Z0-9._\-]", "_", filename)[:160]
        return f"{user_id}/{workspace_id}/{uuid.uuid4().hex}_{safe_name}"

    async def upload_file(self, storage_path: str, content: bytes, mime_type: str) -> str:
        self._ensure_configured()
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{storage_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": mime_type,
            "x-upsert": "true",
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.post(url, content=content, headers=headers)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to upload file to Supabase Storage: {exc}",
            ) from exc

        if resp.status_code not in (200, 201):
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Supabase Storage upload error ({resp.status_code}): {resp.text}",
            )
        return storage_path

    async def download_file(self, storage_path: str) -> bytes:
        self._ensure_configured()
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{storage_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        try:
            async with httpx.AsyncClient(timeout=30.0) as client:
                resp = await client.get(url, headers=headers)
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Failed to download file from Supabase Storage: {exc}",
            ) from exc

        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail=f"Supabase Storage download error ({resp.status_code}): {resp.text}",
            )
        return resp.content

    async def delete_file(self, storage_path: str) -> Optional[str]:
        self._ensure_configured()
        bucket = self.settings.SUPABASE_STORAGE_BUCKET
        url = f"{self.settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{bucket}/{storage_path}"
        headers = {
            "Authorization": f"Bearer {self.settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": self.settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        try:
            async with httpx.AsyncClient(timeout=20.0) as client:
                resp = await client.delete(url, headers=headers)
            if resp.status_code not in (200, 204, 404):
                return f"Storage delete returned {resp.status_code}: {resp.text}"
        except httpx.HTTPError as exc:
            return f"Storage delete failed: {exc}"
        return None
