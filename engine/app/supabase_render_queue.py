"""Supabase/PostgreSQL render queue adapter with atomic RPC job claiming."""
from __future__ import annotations
import uuid
from typing import Any
from .supabase_storage import get_supabase_client
from .config import settings


class RenderQueueDatabaseError(RuntimeError):
    pass


def _client(client=None):
    resolved = client or get_supabase_client()
    if resolved is None:
        raise RenderQueueDatabaseError("Supabase render queue is not configured.")
    return resolved


def _rows(response) -> list[dict[str, Any]]:
    data = getattr(response, "data", None)
    if data is None:
        return []
    if isinstance(data, dict):
        return [data]
    if not isinstance(data, list):
        raise RenderQueueDatabaseError("Supabase returned an invalid queue response.")
    return data


def initialize_queue():
    # Tables and the atomic claim RPC are installed by Supabase migrations.
    return None


def create_job(job: dict, payload: dict, *, client=None):
    import time
    record = {
        "job_id": job["job_id"], "title": job.get("title", "Hifield Film"),
        "owner_id": job.get("owner_id"), "payload": payload, "status": "queued",
        "progress": 0, "message": job.get("message", "Render queued."),
        "output_url": None, "attempts": 0, "created_at": time.time(), "updated_at": time.time(),
    }
    rows = _rows(_client(client).table("render_jobs").insert(record).select("*").execute())
    if not rows:
        raise RenderQueueDatabaseError("Render job insert returned no record.")
    return _public_job(rows[0])


def _public_job(row: dict):
    result = dict(row)
    result.pop("payload", None)
    result.pop("attempts", None)
    result.pop("lease_token", None)
    result.pop("lease_until", None)
    result.pop("worker_id", None)
    return result


def get_job(job_id: str, user_id: str | None = None, *, client=None):
    query = _client(client).table("render_jobs").select("*").eq("job_id", job_id)
    if user_id is not None:
        query = query.eq("owner_id", user_id)
    rows = _rows(query.limit(1).execute())
    if not rows:
        raise FileNotFoundError("Render job not found.")
    return _public_job(rows[0])


def get_worker_job(job_id: str, *, client=None):
    rows = _rows(_client(client).table("render_jobs").select("*").eq("job_id", job_id).limit(1).execute())
    if not rows:
        raise FileNotFoundError("Render job not found.")
    row = dict(rows[0])
    row["payload"] = row.get("payload") or {}
    return row


def update_job(job: dict, *, client=None):
    token = job.get("lease_token")
    if not token:
        raise RenderQueueDatabaseError("A current render worker lease is required to update a cloud job.")
    fields = {
        "status": job.get("status", "queued"), "progress": int(job.get("progress", 0)),
        "message": job.get("message", ""), "output_url": job.get("output_url"),
        "file_size_bytes": job.get("file_size_bytes"), "duration_seconds": job.get("duration_seconds"),
    }
    import time
    fields["updated_at"] = time.time()
    if fields["status"] != "processing":
        fields.update({"lease_token": None, "lease_until": None, "worker_id": None})
    rows = _rows(_client(client).table("render_jobs").update(fields)
                 .eq("job_id", job["job_id"]).eq("lease_token", token).select("job_id").execute())
    if not rows:
        raise RenderQueueDatabaseError("Render worker lease expired or was replaced; stale worker update rejected.")
    return True


def renew_job_lease(job_id: str, lease_token: str, *, client=None) -> bool:
    """Extend a render lease only while the caller still owns its fencing token."""
    import time
    if not lease_token:
        return False
    rows = _rows(_client(client).table("render_jobs").update({
        "lease_until": time.time() + settings.render_lease_seconds,
        "updated_at": time.time(),
    }).eq("job_id", job_id).eq("lease_token", lease_token).select("job_id").execute())
    return bool(rows)


def claim_next_job(*, client=None):
    response = _client(client).rpc("claim_hifield_render_job", {
        "p_worker_id": "hifield-" + uuid.uuid4().hex,
        "p_lease_seconds": settings.render_lease_seconds,
        "p_max_attempts": settings.render_max_attempts,
    }).execute()
    rows = _rows(response)
    if not rows:
        return None
    row = rows[0]
    return {
        "job_id": row["job_id"], "payload": row["payload"],
        "attempts": row["attempts"], "lease_token": row["lease_token"],
    }


def retry_job(job_id: str, user_id: str | None = None, *, client=None):
    import time
    query = (_client(client).table("render_jobs").update({
        "status": "queued", "progress": 0, "message": "Render queued for retry.",
        "output_url": None, "file_size_bytes": None, "duration_seconds": None,
        "updated_at": time.time(), "lease_token": None, "lease_until": None, "worker_id": None,
    }).eq("job_id", job_id).eq("status", "failed").lt("attempts", settings.render_max_attempts))
    if user_id is not None:
        query = query.eq("owner_id", user_id)
    rows = _rows(query.select("job_id").execute())
    return bool(rows)
