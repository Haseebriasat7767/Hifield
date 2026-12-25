"""Private Supabase Storage adapter.

All object keys are namespaced by authenticated owner and project. This module
uses a server-only credential and returns signed URLs rather than public URLs.
It is deliberately opt-in: local development keeps using the existing media
directory until the calling workflow is migrated.
"""
import re
from functools import lru_cache
from pathlib import Path, PurePosixPath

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
    if path.stat().st_size > 6 * 1024 * 1024:
        return _upload_resumable(owner_id, project_id, filename, path, content_type)
    return upload_bytes(owner_id, project_id, filename, path.read_bytes(), content_type)



def _resumable_endpoint() -> str:
    from urllib.parse import urlsplit
    parsed = urlsplit(settings.supabase_url)
    if not parsed.hostname or not parsed.scheme:
        raise StorageConfigurationError("Supabase URL is invalid for resumable uploads.")
    host = parsed.hostname
    if host.endswith(".supabase.co"):
        project_ref = host[:-len(".supabase.co")]
        host = project_ref + ".storage.supabase.co"
    return f"{parsed.scheme}://{host}/storage/v1/upload/resumable"


def _upload_resumable(owner_id: str, project_id: str, filename: str, local_path, content_type: str) -> dict:
    """Upload a large file using Supabase's TUS endpoint in bounded 6 MiB chunks."""
    import base64
    import time
    from pathlib import Path
    from urllib.request import Request, urlopen
    path = Path(local_path)
    key = object_key(owner_id, project_id, filename)
    metadata = {
        "bucketName": settings.supabase_storage_bucket,
        "objectName": key,
        "contentType": content_type,
        "cacheControl": "3600",
    }
    encoded = ",".join(f"{name} {base64.b64encode(value.encode()).decode()}" for name, value in metadata.items())
    headers = {
        "Tus-Resumable": "1.0.0",
        "Upload-Length": str(path.stat().st_size),
        "Upload-Metadata": encoded,
        "x-upsert": "true",
        "apikey": settings.supabase_service_role_key,
        "Authorization": f"Bearer {settings.supabase_service_role_key}",
    }
    request = Request(_resumable_endpoint(), data=b"", headers=headers, method="POST")
    with urlopen(request, timeout=60) as response:
        location = response.headers.get("Location")
        if response.status not in (201, 204) or not location:
            raise RuntimeError("Supabase did not create a resumable upload session.")
    from urllib.parse import urlsplit
    expected = urlsplit(_resumable_endpoint())
    actual = urlsplit(location)
    if (actual.scheme != "https" or actual.hostname != expected.hostname or
            not actual.path.startswith("/storage/v1/upload/resumable/") or
            actual.username or actual.password):
        raise RuntimeError("Supabase returned an unexpected resumable upload URL.")
    chunk_size = 6 * 1024 * 1024
    offset = 0
    with path.open("rb") as stream:
        while True:
            chunk = stream.read(chunk_size)
            if not chunk:
                break
            patch_headers = {
                "Tus-Resumable": "1.0.0",
                "Upload-Offset": str(offset),
                "Content-Type": "application/offset+octet-stream",
                "apikey": settings.supabase_service_role_key,
                "Authorization": f"Bearer {settings.supabase_service_role_key}",
            }
            patch = Request(location, data=chunk, headers=patch_headers, method="PATCH")
            last_error = None
            for attempt in range(3):
                try:
                    with urlopen(patch, timeout=180) as response:
                        if response.status not in (204,):
                            raise RuntimeError("Supabase rejected a resumable upload chunk.")
                        offset = int(response.headers.get("Upload-Offset", offset + len(chunk)))
                    last_error = None
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt < 2:
                        time.sleep(1 + attempt)
            if last_error:
                raise RuntimeError("Resumable upload failed; retry the upload from the beginning.") from last_error
    if offset != path.stat().st_size:
        raise RuntimeError("Resumable upload ended before all bytes were accepted.")
    return {"bucket": settings.supabase_storage_bucket, "key": key, "size_bytes": offset, "resumable": True}


def download_object_to_file(key: str, destination, max_bytes: int = 2 * 1024 * 1024 * 1024) -> Path:
    """Stream a private object through a short-lived signed URL to a bounded local file."""
    from pathlib import Path
    from urllib.request import Request, urlopen
    parts = str(key or "").split("/", 2)
    if len(parts) != 3 or object_key(parts[0], parts[1], parts[2]) != key:
        raise ValueError("Invalid private object key.")
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    url = create_signed_download_url_for_key(key, expires_in=300)
    request = Request(url, headers={"Accept": "application/octet-stream"})
    total = 0
    try:
        with urlopen(request, timeout=120) as response, target.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Private media source exceeds the configured 2 GB limit.")
                output.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    if total == 0:
        target.unlink(missing_ok=True)
        raise RuntimeError("Private media object was empty.")
    return target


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



def download_signed_object_url_to_file(url: str, owner_id: str, destination, max_bytes: int = 2 * 1024 * 1024 * 1024) -> Path:
    """Download only a short-lived signed URL for this owner's private media namespace."""
    from urllib.parse import urlsplit
    from urllib.request import Request, urlopen
    parsed = urlsplit(str(url or ""))
    configured = urlsplit(settings.supabase_url)
    allowed_hosts = {configured.hostname or ""}
    if (configured.hostname or "").endswith(".supabase.co"):
        allowed_hosts.add((configured.hostname or "").replace(".supabase.co", ".storage.supabase.co"))
    prefix = f"/storage/v1/object/sign/{settings.supabase_storage_bucket}/"
    if (parsed.scheme != "https" or parsed.hostname not in allowed_hosts or parsed.username or
            parsed.password or parsed.fragment or not parsed.query or not parsed.path.startswith(prefix)):
        raise PermissionError("Signed media URL is not from the configured private storage bucket.")
    key = parsed.path[len(prefix):]
    parts = key.split("/", 2)
    if len(parts) != 3 or parts[0] != str(owner_id) or parts[1] not in {"audio", "images", "character-library", "render-artifacts"}:
        raise PermissionError("Signed media URL does not belong to this account's media namespace.")
    if object_key(parts[0], parts[1], parts[2]) != key:
        raise PermissionError("Signed media object key is invalid.")
    target = Path(destination)
    target.parent.mkdir(parents=True, exist_ok=True)
    total = 0
    try:
        with urlopen(Request(url, headers={"Accept": "application/octet-stream"}), timeout=120) as response, target.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise ValueError("Private media input exceeds the 2 GB limit.")
                output.write(chunk)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    if total == 0:
        target.unlink(missing_ok=True)
        raise RuntimeError("Private media input was empty.")
    return target
