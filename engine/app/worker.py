"""Autonomous Hifield shot worker.

Run from engine/: python -m app.worker
The worker uses the local SQLite queue and configured Replicate video adapter.
"""
from __future__ import annotations

import json
import logging
import os
import signal
import sqlite3
import time
import uuid
from contextlib import contextmanager

from .config import settings
from .platform_services import DB, init_platform, record_usage_event
from .video import submit_video_job, refresh_video_job, VideoProviderError
from .video_adapters import submit_kling_omni_repair
from .video_continuity import prepare_repair_references, merge_replacement_segment

logging.basicConfig(
    level=os.getenv("HIFIELD_WORKER_LOG_LEVEL", "INFO"),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
log = logging.getLogger("hifield.worker")


class ProviderJobFailed(VideoProviderError):
    """Remote prediction reached a terminal failed/canceled state."""
LEASE_SECONDS = max(300, int(os.getenv("HIFIELD_WORKER_LEASE_SECONDS", "900")))
MAX_ATTEMPTS = max(1, int(os.getenv("HIFIELD_WORKER_MAX_ATTEMPTS", "3")))
POLL_SECONDS = max(2.0, float(os.getenv("HIFIELD_WORKER_POLL_SECONDS", "5")))
VIDEO_TIMEOUT = max(60, int(os.getenv("HIFIELD_WORKER_VIDEO_TIMEOUT", "1800")))
IDLE_SECONDS = max(1.0, float(os.getenv("HIFIELD_WORKER_IDLE_SECONDS", "3")))
_STOP = False


def _stop(*_args):
    global _STOP
    _STOP = True


def _connect():
    conn = sqlite3.connect(DB, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


@contextmanager
def _db():
    conn = _connect()
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def _supabase_worker_enabled() -> bool:
    return (getattr(settings, "platform_data_backend", "sqlite") == "supabase"
            and getattr(settings, "auth_backend", "sqlite") == "supabase"
            and bool(getattr(settings, "supabase_url", ""))
            and bool(getattr(settings, "supabase_service_role_key", "")))


def claim_shot_job():
    """Atomically claim only jobs this worker understands."""
    now = time.time()
    if _supabase_worker_enabled():
        from . import supabase_platform_store as store
        return store.claim_orchestrator_job(now, LEASE_SECONDS)
    with _db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE jobs SET status='queued', lease_until=NULL, updated_at=? "
            "WHERE status='running' AND lease_until IS NOT NULL AND lease_until<? "
            "AND kind IN ('orchestrator_shot','orchestrator_repair')",
            (now, now),
        )
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='queued' AND kind IN ('orchestrator_shot','orchestrator_repair') "
            "ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE jobs SET status='running', attempts=attempts+1, lease_until=?, updated_at=? "
            "WHERE id=? AND status='queued'",
            (now + LEASE_SECONDS, now, row["id"]),
        )
        return {
            "id": row["id"],
            "kind": row["kind"],
            "user_id": row["user_id"],
            "attempts": int(row["attempts"]) + 1,
            "payload": json.loads(row["payload"]),
        }


def _checkpoint_provider_job(job_id: str, local_video_job_id: str, lease_token: str | None = None,
                            user_id: str | None = None):
    if _supabase_worker_enabled():
        from . import supabase_platform_store as store
        if not user_id:
            raise RuntimeError("Supabase worker checkpoint requires the job owner.")
        row = store.get_job(job_id, user_id)
        if not row:
            raise RuntimeError("Job disappeared before provider checkpoint.")
        payload = dict(row.get("payload") or {})
        payload["provider_local_job_id"] = local_video_job_id
        if not lease_token or not store.checkpoint_orchestrator_job(
            job_id, lease_token, time.time(), payload, LEASE_SECONDS
        ):
            raise RuntimeError("Job lease was lost before provider checkpoint.")
        return
    with _connect() as conn:
        row = conn.execute("SELECT payload FROM jobs WHERE id=? AND status='running'", (job_id,)).fetchone()
        if row is None:
            raise RuntimeError("Job lease was lost before provider checkpoint.")
        payload = json.loads(row["payload"])
        payload["provider_local_job_id"] = local_video_job_id
        conn.execute(
            "UPDATE jobs SET payload=?, lease_until=?, updated_at=? WHERE id=? AND status='running'",
            (json.dumps(payload), time.time() + LEASE_SECONDS, time.time(), job_id),
        )


def _heartbeat(job_id: str, lease_token: str | None = None, user_id: str | None = None):
    now = time.time()
    if _supabase_worker_enabled():
        from . import supabase_platform_store as store
        if not user_id:
            raise RuntimeError("Supabase worker heartbeat requires the job owner.")
        row = store.get_job(job_id, user_id)
        if not row or not lease_token or not store.checkpoint_orchestrator_job(
            job_id, lease_token, now, row.get("payload") or {}, LEASE_SECONDS
        ):
            raise RuntimeError("Job lease was lost during provider polling.")
        return
    with _connect() as conn:
        conn.execute(
            "UPDATE jobs SET lease_until=?, updated_at=? WHERE id=? AND status='running'",
            (now + LEASE_SECONDS, now, job_id),
        )


def _finish(job_id: str, result: dict, lease_token: str | None = None):
    if _supabase_worker_enabled():
        from . import supabase_platform_store as store
        if not lease_token or not store.complete_orchestrator_job(job_id, lease_token, time.time(), result):
            raise RuntimeError("Job lease was lost before completion.")
        return
    with _connect() as conn:
        cur = conn.execute(
            "UPDATE jobs SET status='succeeded', result=?, error=NULL, lease_until=NULL, updated_at=? "
            "WHERE id=? AND status='running'",
            (json.dumps(result)[:50000], time.time(), job_id),
        )
        if not cur.rowcount:
            raise RuntimeError("Job lease was lost before completion.")


def _fail(job: dict, error: Exception):
    now = time.time()
    message = f"{type(error).__name__}: {error}"[:2000]
    retry = job["attempts"] < MAX_ATTEMPTS
    if _supabase_worker_enabled():
        from . import supabase_platform_store as store
        status = store.fail_orchestrator_job(job["id"], job.get("lease_token") or "",
                                             now, message, retry, MAX_ATTEMPTS)
        if status is None:
            raise RuntimeError("Job lease was lost before failure could be recorded.")
        log.exception("Shot job %s failed (attempt %s/%s); %s", job["id"], job["attempts"], MAX_ATTEMPTS,
                      "requeued" if status == "queued" else "marked failed", exc_info=error)
        return
    with _connect() as conn:
        row = conn.execute("SELECT payload FROM jobs WHERE id=? AND status='running'", (job["id"],)).fetchone()
        payload = json.loads(row["payload"]) if row else job["payload"]
        if isinstance(error, ProviderJobFailed):
            payload.pop("provider_local_job_id", None)
        conn.execute(
            "UPDATE jobs SET status=?, payload=?, error=?, lease_until=NULL, updated_at=? WHERE id=? AND status='running'",
            ("queued" if retry else "failed", json.dumps(payload), message, now, job["id"]),
        )
    log.exception("Shot job %s failed (attempt %s/%s); %s", job["id"], job["attempts"], MAX_ATTEMPTS, "requeued" if retry else "marked failed", exc_info=error)


def execute_shot_job(job: dict) -> dict:
    payload = job["payload"]
    shot = payload.get("shot") or {}
    prompt = str(shot.get("generation_prompt") or "").strip()
    if not prompt:
        raise ValueError("Shot generation_prompt is missing.")
    duration = max(1, min(15, int(round(float(shot.get("duration_seconds", 5))))))
    aspect_ratio = str(shot.get("aspect_ratio") or os.getenv("HIFIELD_VIDEO_ASPECT_RATIO", "16:9"))
    request = {
        "prompt": prompt,
        "duration_seconds": duration,
        "aspect_ratio": aspect_ratio,
        "project_id": payload.get("project_id"),
    }
    if shot.get("image_url"):
        request["image_url"] = shot["image_url"]
    provider_job_id = payload.get("provider_local_job_id")
    if provider_job_id:
        latest = refresh_video_job(provider_job_id, job["user_id"])
    else:
        latest = submit_video_job(request, job["user_id"])
        provider_job_id = latest.get("job_id")
        if not provider_job_id:
            raise VideoProviderError("Video adapter did not return a local job ID.")
        # Persist immediately so restarts resume polling rather than resubmit.
        _checkpoint_provider_job(job["id"], provider_job_id, job.get("lease_token"), job.get("user_id"))
    deadline = time.time() + VIDEO_TIMEOUT
    while time.time() < deadline:
        status = str(latest.get("status", "")).lower()
        if status in ("succeeded", "successful", "completed"):
            video_url = latest.get("video_url")
            if not video_url:
                raise VideoProviderError("Provider completed without a downloaded local video URL.")
            record_usage_event(
                job["user_id"], "video_generation", "replicate",
                str(latest.get("model") or "configured-video-model"),
                duration, "seconds",
                {"job_id": provider_job_id, "shot_id": shot.get("shot_id"), "plan_id": payload.get("plan_id")},
                payload.get("project_id"),
            )
            return {
                "shot_id": shot.get("shot_id"),
                "plan_id": payload.get("plan_id"),
                "project_id": payload.get("project_id"),
                "status": "succeeded",
                "video_url": video_url,
                "provider": "replicate",
                "model": latest.get("model"),
                "duration_seconds": duration,
                "provider_job_id": provider_job_id,
                "storage_bucket": latest.get("storage_bucket"),
                "storage_object_key": latest.get("storage_object_key"),
                "prompt": prompt,
            }
        if status in ("failed", "canceled", "cancelled"):
            raise ProviderJobFailed(str(latest.get("error") or f"Provider job ended with status {status}."))
        _heartbeat(job["id"], job.get("lease_token"), job.get("user_id"))
        time.sleep(POLL_SECONDS)
        latest = refresh_video_job(provider_job_id, job["user_id"])
    raise TimeoutError(f"Video job did not finish within {VIDEO_TIMEOUT} seconds; provider job {provider_job_id} may still be running.")



def _update_repair_task(task_id: str, status: str, updates: dict | None = None,
                        user_id: str | None = None, plan_id: str | None = None):
    if _supabase_worker_enabled():
        if not user_id or not plan_id:
            raise RuntimeError("Supabase repair-task updates require owner and plan scope.")
        from .platform_services import _get_plan_record, _update_plan_artifact
        row = _get_plan_record(user_id, plan_id, "repair_task", task_id)
        if not row:
            return
        task = dict(row["payload"])
        if updates:
            task.update(updates)
        task["status"] = status
        if not _update_plan_artifact(user_id, plan_id, "repair_task", task_id,
                                     task, status, time.time()):
            raise RuntimeError("Repair task changed before worker checkpoint.")
        return
    with _db() as conn:
        row = conn.execute("SELECT task_json FROM plan_repair_tasks WHERE id=?", (task_id,)).fetchone()
        if not row:
            return
        task = json.loads(row["task_json"])
        if updates:
            task.update(updates)
        task["status"] = status
        conn.execute("UPDATE plan_repair_tasks SET task_json=?,status=? WHERE id=?",
                     (json.dumps(task)[:100000], status, task_id))


def _repair_usage_already_recorded(user_id: str, provider_job_id: str) -> bool:
    try:
        with _db() as conn:
            row = conn.execute(
                "SELECT 1 FROM usage WHERE user_id=? AND task='video_repair' AND metadata LIKE ? LIMIT 1",
                (user_id, "%" + provider_job_id + "%"),
            ).fetchone()
        return row is not None
    except sqlite3.Error:
        return False


def _share_repair_inputs(prepared: dict, owner_id: str, project_id: str | None, repair_task_id: str) -> dict:
    """Move generated repair inputs into private shared storage before provider submission."""
    if getattr(settings, "media_storage_backend", "local") != "supabase":
        return prepared
    from pathlib import Path
    from urllib.parse import urlsplit
    from .video_continuity import MEDIA_ROOT
    from .supabase_storage import upload_file, create_signed_download_url, create_signed_download_url_for_key, object_key

    project_scope = project_id or "media"
    repair_folder = Path(prepared["source_segment_url"]).parent.name
    if not repair_folder or repair_folder in {".", ".."}:
        raise VideoProviderError("Repair input folder is invalid.")

    def local_media_path(url: str) -> Path:
        parsed = urlsplit(url)
        if parsed.scheme:
            base = urlsplit(settings.public_base_url)
            if parsed.scheme != "https" or parsed.netloc != base.netloc:
                raise VideoProviderError("Repair reference URL is outside the configured Hifield origin.")
            media_path = parsed.path
        else:
            media_path = url
        if not media_path.startswith("/media/"):
            raise VideoProviderError("Repair references must resolve to Hifield media paths.")
        relative = media_path[len("/media/"):]
        path = (Path(MEDIA_ROOT) / relative).resolve()
        if Path(MEDIA_ROOT).resolve() not in path.parents or not path.is_file():
            raise VideoProviderError("A repair reference is unavailable on this worker; migrate that source asset to shared storage.")
        return path

    def upload_reference(url: str, index: int, content_type: str) -> str:
        value = str(url or "").strip()
        parsed = urlsplit(value)
        key = None
        if value.startswith("supabase-object://"):
            key = value[len("supabase-object://"):]
        elif parsed.scheme == "https":
            configured = urlsplit(getattr(settings, "supabase_url", ""))
            allowed_hosts = {configured.hostname or ""}
            if (configured.hostname or "").endswith(".supabase.co"):
                allowed_hosts.add((configured.hostname or "").replace(".supabase.co", ".storage.supabase.co"))
            prefix = f"/storage/v1/object/sign/{getattr(settings, "supabase_storage_bucket", "hifield-assets")}/"
            if parsed.hostname in allowed_hosts and parsed.path.startswith(prefix) and parsed.query and not parsed.username and not parsed.password:
                key = parsed.path[len(prefix):]
        if key:
            parts = key.split("/", 2)
            if len(parts) != 3 or parts[0] != str(owner_id) or parts[1] not in {project_scope, "images", "character-library"}:
                raise VideoProviderError("A private repair reference does not belong to this account/project.")
            try:
                object_key(parts[0], parts[1], parts[2])
            except ValueError as exc:
                raise VideoProviderError("A private repair reference has an invalid object key.") from exc
            return create_signed_download_url_for_key(key, 300)
        path = local_media_path(value)
        filename = f"ref_{index}_{path.name}"
        stored = upload_file(owner_id, project_scope,
                             f"repair_inputs/{repair_folder}/{filename}", path, content_type)
        return create_signed_download_url(owner_id, project_scope,
                                           f"repair_inputs/{repair_folder}/{filename}", 300)

    shared = dict(prepared)
    shared["reference_video_url"] = upload_reference(
        prepared["source_segment_url"], 0, "video/mp4"
    )
    shared["reference_image_urls"] = [
        upload_reference(url, index + 1, "image/jpeg" if url.lower().split("?")[0].endswith((".jpg", ".jpeg")) else "image/png")
        for index, url in enumerate(prepared["reference_image_urls"])
    ]
    neighbor_urls = []
    for index, url in enumerate(prepared.get("neighbor_frame_urls") or []):
        if not url:
            neighbor_urls.append(None)
            continue
        matching = next((candidate for candidate in prepared["reference_image_urls"]
                         if urlsplit(candidate).path == urlsplit(url).path), None)
        neighbor_urls.append(
            shared["reference_image_urls"][prepared["reference_image_urls"].index(matching)]
            if matching else upload_reference(url, len(neighbor_urls) + 10, "image/jpeg")
        )
    shared["neighbor_frame_urls"] = neighbor_urls
    return shared


def execute_repair_job(job: dict) -> dict:
    payload = job["payload"]
    task = payload.get("repair_task") or {}
    task_id = str(payload.get("repair_task_id") or task.get("task_id") or "")
    if not task_id or not task.get("source_video_url"):
        raise ValueError("Repair task is missing its source video or task ID.")
    if not settings.public_base_url.startswith("https://"):
        raise VideoProviderError("Set HIFIELD_PUBLIC_BASE_URL to a public HTTPS origin before submitting Kling repairs.")
    refs = task.get("canonical_references") or []
    canonical = next((item for item in refs if item.get("reference_image_url", "").startswith("/media/")), None)
    if not canonical:
        raise ValueError("The repair task needs at least one local canonical image reference.")
    neighbor_context = task.get("neighbor_context") or {}
    neighbor_video_urls = {
        "previous": (neighbor_context.get("previous") or {}).get("video_url"),
        "next": (neighbor_context.get("next") or {}).get("video_url"),
    }
    prepared = prepare_repair_references(
        task["source_video_url"], float(task.get("target_timestamp_seconds", 0)),
        task_id, canonical["reference_image_url"], settings.public_base_url,
        neighbor_video_urls=neighbor_video_urls,
    )
    prepared = _share_repair_inputs(prepared, job["user_id"], payload.get("project_id"), task_id)
    prompt = str(task.get("repair_prompt") or "").strip()
    if not prompt:
        raise ValueError("Repair prompt is empty.")
    prompt = (
        prompt + "\n\nEDIT <<<video_1>>> as the base footage. Preserve its timing, motion, "
        "camera movement and original sound. Use <<<image_1>>> as canonical identity reference, "
        "and the remaining images as original boundary context. Repair only the named issue."
    )[:3900]
    duration = max(3, min(10, int(round(prepared["segment_duration_seconds"]))))
    provider_job_id = payload.get("provider_local_job_id")
    if provider_job_id:
        latest = refresh_video_job(provider_job_id, job["user_id"])
    else:
        latest = submit_kling_omni_repair({
            "prompt": prompt,
            "duration_seconds": duration,
            "aspect_ratio": str(task.get("aspect_ratio") or "16:9"),
            "reference_video_url": prepared["reference_video_url"],
            "reference_image_urls": prepared["reference_image_urls"],
            "project_id": payload.get("project_id"),
        }, owner_id=job["user_id"])
        provider_job_id = latest.get("job_id")
        if not provider_job_id:
            raise VideoProviderError("Kling Omni adapter did not return a local job ID.")
        _checkpoint_provider_job(job["id"], provider_job_id, job.get("lease_token"), job.get("user_id"))
    deadline = time.time() + VIDEO_TIMEOUT
    while time.time() < deadline:
        status = str(latest.get("status", "")).lower()
        if status in ("succeeded", "successful", "completed"):
            replacement_url = latest.get("video_url")
            if not replacement_url:
                raise VideoProviderError("Kling completed without a downloaded replacement video.")
            raw_replacement_url = replacement_url
            generated_duration_seconds = float(prepared["segment_duration_seconds"])
            duration_seconds = float(task.get("source_duration_seconds") or generated_duration_seconds)
            if not _repair_usage_already_recorded(job["user_id"], provider_job_id):
                record_usage_event(
                    job["user_id"], "video_repair", "replicate",
                    str(latest.get("model") or settings.video_repair_model),
                    generated_duration_seconds, "seconds",
                    {"job_id": provider_job_id, "repair_task_id": task_id,
                     "shot_id": task.get("shot_id"), "plan_id": payload.get("plan_id")},
                    payload.get("project_id"),
                )
            replacement_url = merge_replacement_segment(
                task["source_video_url"], raw_replacement_url, prepared["segment_start_seconds"],
                prepared["segment_duration_seconds"],
            )
            replacement_storage_object_key = None
            replacement_storage_bucket = None
            if getattr(settings, "media_storage_backend", "local") == "supabase":
                from pathlib import Path
                from .video_continuity import MEDIA_ROOT
                from .supabase_storage import upload_file, create_signed_download_url
                merged_name = Path(replacement_url).name
                merged_path = Path(MEDIA_ROOT) / "repair_merged" / merged_name
                project_scope = payload.get("project_id") or "media"
                stored = upload_file(job["user_id"], project_scope,
                                     f"repair_merged/{merged_name}", merged_path, "video/mp4")
                replacement_storage_bucket = stored["bucket"]
                replacement_storage_object_key = stored["key"]
                replacement_url = create_signed_download_url(
                    job["user_id"], project_scope, f"repair_merged/{merged_name}", 300
                )
            return {
                "repair_task_id": task_id, "plan_id": payload.get("plan_id"),
                "shot_id": task.get("shot_id"), "status": "replacement_ready_for_review",
                "source_video_url": task["source_video_url"],
                "replacement_video_url": replacement_url, "generated_segment_url": raw_replacement_url,
                "generated_segment_storage_bucket": latest.get("storage_bucket"),
                "generated_segment_storage_object_key": latest.get("storage_object_key"),
                "replacement_storage_bucket": replacement_storage_bucket,
                "replacement_storage_object_key": replacement_storage_object_key,
                "duration_seconds": duration_seconds, "generated_duration_seconds": generated_duration_seconds,
                "segment_start_seconds": prepared["segment_start_seconds"],
                "neighbor_reference_urls": prepared["neighbor_frame_urls"],
                "canonical_reference_url": canonical["reference_image_url"],
                "provider": "replicate", "model": latest.get("model") or settings.video_repair_model,
                "provider_job_id": provider_job_id, "repair_prompt": prompt,
            }
        if status in ("failed", "canceled", "cancelled"):
            raise ProviderJobFailed(str(latest.get("error") or "Kling repair generation failed."))
        _heartbeat(job["id"], job.get("lease_token"), job.get("user_id"))
        time.sleep(POLL_SECONDS)
        latest = refresh_video_job(provider_job_id, job["user_id"])
    raise TimeoutError(f"Repair job did not finish within {VIDEO_TIMEOUT} seconds; provider job {provider_job_id} may still be running.")

def run_once() -> bool:
    job = claim_shot_job()
    if not job:
        return False
    log.info("Claimed %s job %s (attempt %s)", job.get("kind"), job["id"], job["attempts"])
    try:
        if job.get("kind") == "orchestrator_repair":
            result = execute_repair_job(job)
            _finish(job["id"], result, job.get("lease_token"))
            _update_repair_task(result["repair_task_id"], "replacement_ready_for_review", result,
                                job.get("user_id"), (job.get("payload") or {}).get("plan_id"))
        else:
            result = execute_shot_job(job)
            _finish(job["id"], result, job.get("lease_token"))
        log.info("Completed %s job %s", job.get("kind"), job["id"])
    except Exception as exc:
        _fail(job, exc)
        if job.get("kind") == "orchestrator_repair":
            status = "queued" if job["attempts"] < MAX_ATTEMPTS else "failed"
            _update_repair_task(job["payload"].get("repair_task_id", ""), status,
                                {"last_error": str(exc)[:1000]}, job.get("user_id"),
                                (job.get("payload") or {}).get("plan_id"))
    return True


_LAST_STORAGE_MAINTENANCE = 0.0
STORAGE_MAINTENANCE_INTERVAL = max(300, int(os.getenv("HIFIELD_STORAGE_MAINTENANCE_INTERVAL", "900")))


def run_storage_maintenance_once() -> dict:
    """Scan pending uploads and enforce per-account storage retention."""
    from .platform_services import scan_pending_storage_assets, cleanup_abandoned_storage_assets
    scan_result = scan_pending_storage_assets(limit=50)
    with _db() as conn:
        owners = [row["user_id"] for row in conn.execute(
            "SELECT DISTINCT user_id FROM storage_assets "
            "WHERE status IN ('pending_upload','rejected','pending_scan','quarantined')"
        ).fetchall()]
    deleted = failed = 0
    for owner_id in owners:
        result = cleanup_abandoned_storage_assets({"id": owner_id})
        deleted += result["deleted_count"]
        failed += result["failed_count"]
    return {"scan": scan_result, "deleted_count": deleted, "cleanup_failures": failed}


def main():
    global _LAST_STORAGE_MAINTENANCE
    init_platform()
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    log.info("Hifield worker started; queue=%s max_attempts=%s", DB, MAX_ATTEMPTS)
    while not _STOP:
        try:
            now = time.time()
            if now - _LAST_STORAGE_MAINTENANCE >= STORAGE_MAINTENANCE_INTERVAL:
                try:
                    result = run_storage_maintenance_once()
                    log.info("Storage maintenance: %s", result)
                except Exception:
                    # Missing scanner configuration must not activate assets;
                    # report it and retry on the next maintenance interval.
                    log.exception("Storage maintenance unavailable; assets remain non-public")
                _LAST_STORAGE_MAINTENANCE = now
            if not run_once():
                time.sleep(IDLE_SECONDS)
        except Exception:
            log.exception("Worker loop error")
            time.sleep(IDLE_SECONDS)
    log.info("Hifield worker stopped")


if __name__ == "__main__":
    main()
