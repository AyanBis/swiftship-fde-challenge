"""Source-file storage abstraction for local development and Vercel Blob."""

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

import httpx
from fastapi import status

from app.core.exceptions import AppError


def sanitize_filename(filename: str) -> str:
    """Strip directory components and unsafe characters to prevent path traversal."""
    base = Path(filename or "upload.dat").name
    cleaned = re.sub(r"[^A-Za-z0-9._-]", "_", base)
    return cleaned[:180] or "upload.dat"


@dataclass(frozen=True)
class StoredArtifact:
    uri: str
    provider: str
    size_bytes: int


class SourceStorageProvider(Protocol):
    def save(self, *, batch_key: str, filename: str, content: bytes) -> StoredArtifact:
        ...


class LocalScratchStorage:
    """Ephemeral local/tmp storage used only in local development and tests."""

    def __init__(self, base_dir: Path | None = None) -> None:
        self.base_dir = base_dir or Path("/tmp/swiftship_uploads")

    def save(self, *, batch_key: str, filename: str, content: bytes) -> StoredArtifact:
        safe_name = sanitize_filename(filename)
        safe_key = re.sub(r"[^A-Za-z0-9._-]", "_", batch_key)
        target_dir = self.base_dir / safe_key
        target_dir.mkdir(parents=True, exist_ok=True)
        target_path = target_dir / safe_name
        target_path.write_bytes(content)
        return StoredArtifact(
            uri=f"local://{safe_key}/{safe_name}",
            provider="local_scratch",
            size_bytes=len(content),
        )


class VercelBlobStorage:
    """Persistent upload storage using the Vercel Blob REST API."""

    def __init__(self, token: str) -> None:
        self.token = token

    def save(self, *, batch_key: str, filename: str, content: bytes) -> StoredArtifact:
        safe_name = sanitize_filename(filename)
        safe_key = re.sub(r"[^A-Za-z0-9._-]", "_", batch_key)
        pathname = f"swiftship/uploads/{safe_key}/{safe_name}"

        resp = httpx.put(
            f"https://blob.vercel-storage.com/{pathname}",
            headers={
                "Authorization": f"Bearer {self.token}",
                "x-api-version": "7",
                "x-vercel-blob-access": "private",
                "x-content-type": "application/octet-stream",
            },
            content=content,
            timeout=20.0,
        )
        if resp.status_code >= 400:
            raise AppError(
                message="Failed to persist uploaded source file to Vercel Blob.",
                code="BLOB_UPLOAD_FAILED",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )
        data = resp.json()
        return StoredArtifact(
            uri=str(data.get("url") or f"blob://{pathname}"),
            provider="vercel_blob",
            size_bytes=len(content),
        )


def get_storage_provider(
    blob_token: str | None = None,
    *,
    is_vercel: bool = False,
) -> SourceStorageProvider:
    """Return Vercel Blob in production or LocalScratchStorage in local dev/test.

    In Vercel production without BLOB_READ_WRITE_TOKEN, fail closed rather than
    pretending ephemeral /tmp storage is persistent.
    """
    if blob_token:
        return VercelBlobStorage(blob_token)
    if is_vercel:
        raise AppError(
            message="Persistent upload storage (BLOB_READ_WRITE_TOKEN) is not configured for production.",
            code="PERSISTENT_STORAGE_UNCONFIGURED",
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        )
    return LocalScratchStorage()
