"""Storage facade for render artifacts; local mode remains the safe default."""
from pathlib import Path
from .config import settings

OBJECT_MARKER = "supabase-object://"
RENDER_STORAGE_NAMESPACE = "render-artifacts"


def use_remote_media() -> bool:
    backend = settings.media_storage_backend
    if backend not in {"local", "supabase"}:
        raise RuntimeError("HIFIELD_MEDIA_STORAGE_BACKEND must be 'local' or 'supabase'.")
    return backend == "supabase"


def upload_render_output(owner_id: str | None, job_id: str, path: Path) -> str:
    """Persist a render to private storage and return an internal object reference."""
    if not owner_id:
        raise ValueError("A render owner is required for private media storage.")
    from .supabase_storage import upload_file
    uploaded = upload_file(owner_id, RENDER_STORAGE_NAMESPACE, f"renders/{job_id}.mp4",
                            path, "video/mp4")
    return OBJECT_MARKER + uploaded["key"]


def resolve_private_media_reference(reference: str, owner_id: str | None) -> str:
    """Return a short-lived signed URL only after the caller has owner-scoped the job."""
    if not isinstance(reference, str) or not reference.startswith(OBJECT_MARKER):
        return reference
    if not owner_id:
        raise PermissionError("An authenticated owner is required for private media.")
    key = reference[len(OBJECT_MARKER):]
    parts = key.split("/", 2)
    if len(parts) != 3 or parts[0] != owner_id or parts[1] != RENDER_STORAGE_NAMESPACE:
        raise PermissionError("Private media reference does not belong to this owner.")
    from .supabase_storage import create_signed_download_url_for_key, object_key
    try:
        object_key(parts[0], parts[1], parts[2])
    except ValueError as exc:
        raise PermissionError("Private media reference is invalid.") from exc
    return create_signed_download_url_for_key(key, expires_in=300)


def download_render_input(reference: str, owner_id: str | None, destination: Path) -> Path:
    """Resolve an authorized private object reference into worker-local staging."""
    if not owner_id or not isinstance(reference, str) or not reference.startswith(OBJECT_MARKER):
        raise PermissionError("An authenticated owner and private object reference are required.")
    key = reference[len(OBJECT_MARKER):]
    parts = key.split("/", 2)
    if len(parts) != 3 or parts[0] != owner_id:
        raise PermissionError("Private media input does not belong to this owner.")
    from .supabase_storage import download_object_to_file, object_key
    try:
        object_key(parts[0], parts[1], parts[2])
    except ValueError as exc:
        raise PermissionError("Private media input reference is invalid.") from exc
    return download_object_to_file(key, destination)
