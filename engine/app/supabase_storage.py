"""Private Supabase Storage adapter.

All object keys are namespaced by authenticated owner and project. This module
uses a server-only credential and returns signed URLs rather than public URLs.
It is deliberately opt-in: local development keeps using the existing media
directory until the calling workflow is migrated.
"""
import re
from functools import lru_cache
from pathlib import PurePosixPath

from .config import settings


class StorageConfigurationError(RuntimeError):
    """Raised when Supabase Storage is requested without server credentials."""


def storage_configured() -> bool:
    return bool(settings.supabase_url and settings.supabase_service_role_key and settings.supabase_storage_bucket)


def _safe_segment(value: str, field: str) -> str:
    value = str(value or "").strip()
    if not value or value in {".", ".."} or "/" in value or "\\" in value or not re.fullmatch(r"[A-Za-z0-9._-]{1,160}", value):
        raise ValueError(f"Invalid {field}.")
    return value


def object_key(owner_id: str, project_id: str, filename: str) -> str:
    owner = _safe_segment(owner_id, "owner_id")
    project = _safe_segment(project_id, "project_id")
    parts = PurePosixPath(str(filename or "")).parts
    if not parts or any(part in {"", ".", ".."} for part in parts):
        raise ValueError("Invalid filename.")
    safe_parts = [_safe_segment(part, "filename") for part in parts]
    return "/".join([owner, project, *safe_parts])


@lru_cache(maxsize=1)
def _client():
    if not storage_configured():
        raise StorageConfigurationError("Supabase Storage is not configured.")
    from supabase import create_client
    return create_client(settings.supabase_url, settings.supabase_service_role_key)


def upload_bytes(owner_id: str, project_id: str, filename: str, content: bytes, content_type: str = "application/octet-stream") -> dict:
    """Upload bytes to the private bucket; caller must authorize owner/project first."""
    if not isinstance(content, bytes):
        raise TypeError("content must be bytes")
    key = object_key(owner_id, project_id, filename)
    result = _client().storage.from_(settings.supabase_storage_bucket).upload(
        key, content, file_options={"content-type": content_type, "upsert": "true"}
    )
    return {"bucket": settings.supabase_storage_bucket, "key": key, "result": result}



def upload_file(owner_id: str, project_id: str, filename: str, local_path, content_type: str = "application/octet-stream") -> dict:
    """Upload a completed local file into the private owner/project namespace."""
    from pathlib import Path
    path = Path(local_path)
    if not path.is_file():
        raise FileNotFoundError("Storage upload source file does not exist.")
    # Supabase recommends resumable/TUS uploads for files above 6 MB.
    # Fail closed until the dedicated resumable adapter is configured.
    if path.stat().st_size > 6 * 1024 * 1024:
        raise ValueError("Render output exceeds the 6 MB standard-upload limit; resumable storage upload is required.")
    return upload_bytes(owner_id, project_id, filename, path.read_bytes(), content_type)


def create_signed_download_url_for_key(key: str, expires_in: int = 300) -> str:
    """Sign a canonical object key after the API has authorized its owner."""
    if not isinstance(expires_in, int) or not 1 <= expires_in <= 3600:
        raise ValueError("expires_in must be between 1 and 3600 seconds.")
    parts = str(key or "").split("/", 2)
    if len(parts) != 3 or object_key(parts[0], parts[1], parts[2]) != key:
        raise ValueError("Invalid private object key.")
    result = _client().storage.from_(settings.supabase_storage_bucket).create_signed_url(key, expires_in)
    if isinstance(result, dict):
        url = result.get("signedURL") or result.get("signedUrl")
    else:
        url = getattr(result, "signed_url", None)
    if not url:
        raise RuntimeError("Supabase did not return a signed download URL.")
    return url

def create_signed_download_url(owner_id: str, project_id: str, filename: str, expires_in: int = 300) -> str:
    """Create a short-lived URL after the API has verified asset ownership."""
    if not isinstance(expires_in, int) or not 1 <= expires_in <= 3600:
        raise ValueError("expires_in must be between 1 and 3600 seconds.")
    key = object_key(owner_id, project_id, filename)
    return create_signed_download_url_for_key(key, expires_in)


def delete_object(owner_id: str, project_id: str, filename: str) -> dict:
    """Delete one owner/project-scoped object after API-level authorization."""
    key = object_key(owner_id, project_id, filename)
    result = _client().storage.from_(settings.supabase_storage_bucket).remove([key])
    return {"bucket": settings.supabase_storage_bucket, "key": key, "result": result}


def get_supabase_client():
    """Return the cached server-side Supabase client for database repositories."""
    return _client()
