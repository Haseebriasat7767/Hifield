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


def claim_shot_job():
    """Atomically claim only jobs this worker understands."""
    now = time.time()
    with _db() as conn:
        conn.execute("BEGIN IMMEDIATE")
        conn.execute(
            "UPDATE jobs SET status='queued', lease_until=NULL, updated_at=? "
            "WHERE status='running' AND lease_until IS NOT NULL AND lease_until<? "
            "AND kind='orchestrator_shot'",
            (now, now),
        )
        row = conn.execute(
            "SELECT * FROM jobs WHERE status='queued' AND kind='orchestrator_shot' "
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
            "user_id": row["user_id"],
            "attempts": int(row["attempts"]) + 1,
            "payload": json.loads(row["payload"]),
        }


def _checkpoint_provider_job(job_id: str, local_video_job_id: str):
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


def _heartbeat(job_id: str):
    now = time.time()
    with _connect() as conn:
        conn.execute(
            "UPDATE jobs SET lease_until=?, updated_at=? WHERE id=? AND status='running'",
            (now + LEASE_SECONDS, now, job_id),
        )


def _finish(job_id: str, result: dict):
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
    }
    if shot.get("image_url"):
        request["image_url"] = shot["image_url"]
    provider_job_id = payload.get("provider_local_job_id")
    if provider_job_id:
        latest = refresh_video_job(provider_job_id)
    else:
        latest = submit_video_job(request)
        provider_job_id = latest.get("job_id")
        if not provider_job_id:
            raise VideoProviderError("Video adapter did not return a local job ID.")
        # Persist immediately so restarts resume polling rather than resubmit.
        _checkpoint_provider_job(job["id"], provider_job_id)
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
                "prompt": prompt,
            }
        if status in ("failed", "canceled", "cancelled"):
            raise ProviderJobFailed(str(latest.get("error") or f"Provider job ended with status {status}."))
        _heartbeat(job["id"])
        time.sleep(POLL_SECONDS)
        latest = refresh_video_job(provider_job_id)
    raise TimeoutError(f"Video job did not finish within {VIDEO_TIMEOUT} seconds; provider job {provider_job_id} may still be running.")


def run_once() -> bool:
    job = claim_shot_job()
    if not job:
        return False
    log.info("Claimed shot %s (job %s, attempt %s)", job["payload"].get("shot", {}).get("shot_id"), job["id"], job["attempts"])
    try:
        result = execute_shot_job(job)
        _finish(job["id"], result)
        log.info("Completed shot job %s -> %s", job["id"], result.get("video_url"))
    except Exception as exc:
        _fail(job, exc)
    return True


def main():
    init_platform()
    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)
    log.info("Hifield worker started; queue=%s max_attempts=%s", DB, MAX_ATTEMPTS)
    while not _STOP:
        try:
            if not run_once():
                time.sleep(IDLE_SECONDS)
        except Exception:
            log.exception("Worker loop error")
            time.sleep(IDLE_SECONDS)
    log.info("Hifield worker stopped")


if __name__ == "__main__":
    main()
