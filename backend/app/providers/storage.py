"""Private Supabase Storage provider for placement uploads and Excel reports."""

from __future__ import annotations

import re
from uuid import UUID

from supabase import Client, create_client

from app.core.config import Settings
from app.core.exceptions import ServiceUnavailableError

_SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: str) -> str:
    """Strip path traversal and unsafe characters from user-supplied filenames."""
    base = filename.replace("\\", "/").split("/")[-1].strip()
    cleaned = _SAFE_FILENAME_RE.sub("_", base).strip("._")
    return cleaned[:120] or "upload"


class SupabaseStorageProvider:
    """Wraps private Supabase Storage buckets (never exposes service_role to clients)."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client: Client | None = None

    def _get_client(self) -> Client:
        if not self.settings.supabase_url or not self.settings.supabase_service_role_key:
            raise ServiceUnavailableError(
                "Supabase Storage credentials are not configured on the backend.",
                code="STORAGE_NOT_CONFIGURED",
            )
        if self._client is None:
            self._client = create_client(
                self.settings.supabase_url,
                self.settings.supabase_service_role_key,
            )
        return self._client

    @staticmethod
    def build_document_path(user_id: UUID, document_id: UUID, filename: str) -> str:
        return f"{user_id}/{document_id}/{sanitize_filename(filename)}"

    @staticmethod
    def build_report_path(user_id: UUID, document_id: UUID, version: int) -> str:
        return f"{user_id}/{document_id}/report_v{version}.xlsx"

    def upload_bytes(self, *, bucket: str, path: str, data: bytes, content_type: str) -> str:
        client = self._get_client()
        try:
            client.storage.from_(bucket).upload(
                path=path,
                file=data,
                file_options={"content-type": content_type, "upsert": "false"},
            )
            return path
        except Exception as exc:  # noqa: BLE001
            raise ServiceUnavailableError(
                f"Failed to upload file to Supabase Storage bucket '{bucket}'. Ensure the private bucket exists. ({exc})",
                code="STORAGE_UPLOAD_FAILED",
            ) from exc

    def download_bytes(self, *, bucket: str, path: str) -> bytes:
        client = self._get_client()
        try:
            return client.storage.from_(bucket).download(path)
        except Exception as exc:  # noqa: BLE001
            raise ServiceUnavailableError(
                f"Failed to download file from Supabase Storage bucket '{bucket}'. ({exc})",
                code="STORAGE_DOWNLOAD_FAILED",
            ) from exc

    def create_signed_download_url(self, *, bucket: str, path: str, expires_in: int | None = None) -> str:
        client = self._get_client()
        ttl = expires_in or self.settings.signed_url_ttl_seconds
        try:
            res = client.storage.from_(bucket).create_signed_url(path, ttl)
            url = res.get("signedURL") or res.get("signedUrl")
            if not url:
                raise ValueError("Signed URL missing in Supabase response.")
            return str(url)
        except Exception as exc:  # noqa: BLE001
            raise ServiceUnavailableError(
                f"Failed to generate signed download URL. ({exc})",
                code="STORAGE_SIGNED_URL_FAILED",
            ) from exc
