"""Durable render queue with SQLite-local and optional Supabase/PostgreSQL backends.

The cloud backend uses atomic PostgreSQL claims and lease-token fencing. Render
inputs remain local; completed outputs can be placed in private shared storage.
"""
import json
import sqlite3
import time
from pathlib import Path
from contextlib import contextmanager
from .config import settings

DB_PATH = (Path(__file__).resolve().parent.parent / settings.render_db).resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


def _connect():
    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA busy_timeout=30000")
    return connection


@contextmanager
def _connection():
    db = _connect()
    try:
        yield db
        db.commit()
    finally:
        db.close()


def _use_supabase() -> bool:
    return settings.render_backend == "supabase"


def initialize_queue():
    if _use_supabase():
        from .supabase_render_queue import initialize_queue as initialize_cloud
        return initialize_cloud()
    with _connection() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS render_jobs (
                job_id TEXT PRIMARY KEY,
                title TEXT NOT NULL DEFAULT 'Hifield Film',
                owner_id TEXT,
                payload TEXT NOT NULL,
                status TEXT NOT NULL,
                progress INTEGER NOT NULL DEFAULT 0,
                message TEXT NOT NULL,
                output_url TEXT,
                file_size_bytes INTEGER,
                duration_seconds REAL,
                attempts INTEGER NOT NULL DEFAULT 0,
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        columns = {row["name"] for row in db.execute("PRAGMA table_info(render_jobs)").fetchall()}
        if "title" not in columns:
            db.execute("ALTER TABLE render_jobs ADD COLUMN title TEXT NOT NULL DEFAULT 'Hifield Film'")
        if "owner_id" not in columns:
            db.execute("ALTER TABLE render_jobs ADD COLUMN owner_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_render_jobs_queue ON render_jobs(status, created_at)")
        # A process restart must not strand a job in the processing state.
        db.execute("""
            UPDATE render_jobs
            SET status='queued', progress=0, message='Recovered after engine restart.',
                updated_at=?
            WHERE status='processing'
        """, (time.time(),))


def create_job(job: dict, payload: dict):
    if _use_supabase():
        from .supabase_render_queue import create_job as create_cloud
        return create_cloud(job, payload)
    now = time.time()
    with _connection() as db:
        db.execute("""
            INSERT INTO render_jobs
            (job_id, title, owner_id, payload, status, progress, message, output_url, attempts, created_at, updated_at)
            VALUES (?, ?, ?, ?, 'queued', 0, ?, NULL, 0, ?, ?)
        """, (job["job_id"], job.get("title", "Hifield Film"), job.get("owner_id"), json.dumps(payload), job["message"], now, now))
    return get_job(job["job_id"])


def get_worker_job(job_id: str):
    """Read the private render payload for the active worker only."""
    if _use_supabase():
        from .supabase_render_queue import get_worker_job as get_cloud
        return get_cloud(job_id)
    with _connection() as db:
        row = db.execute("SELECT * FROM render_jobs WHERE job_id=?", (job_id,)).fetchone()
    if row is None:
        raise FileNotFoundError("Render job not found.")
    result = dict(row)
    result["payload"] = json.loads(result["payload"])
    return result


def _resolve_output_reference(result: dict, user_id: str | None) -> dict:
    if str(result.get("output_url") or "").startswith("supabase-object://"):
        from .media_storage import resolve_private_media_reference
        result["output_url"] = resolve_private_media_reference(result["output_url"], user_id)
    return result


def get_job(job_id: str, user_id: str | None = None):
    if _use_supabase():
        from .supabase_render_queue import get_job as get_cloud
        return _resolve_output_reference(get_cloud(job_id, user_id), user_id)
    with _connection() as db:
        if user_id is None:
            row = db.execute("SELECT * FROM render_jobs WHERE job_id=?", (job_id,)).fetchone()
        else:
            row = db.execute("SELECT * FROM render_jobs WHERE job_id=? AND owner_id=?", (job_id, user_id)).fetchone()
    if row is None:
        raise FileNotFoundError("Render job not found.")
    result = dict(row)
    result.pop("payload", None)
    result.pop("attempts", None)
    return _resolve_output_reference(result, user_id)


def update_job(job: dict):
    if _use_supabase():
        from .supabase_render_queue import update_job as update_cloud
        return update_cloud(job)
    now = time.time()
    with _connection() as db:
        db.execute("""
            UPDATE render_jobs SET status=?, progress=?, message=?, output_url=?,
                file_size_bytes=?, duration_seconds=?, updated_at=?
            WHERE job_id=?
        """, (
            job.get("status", "queued"), int(job.get("progress", 0)),
            job.get("message", ""), job.get("output_url"),
            job.get("file_size_bytes"), job.get("duration_seconds"), now,
            job["job_id"],
        ))


def renew_job_lease(job_id: str, lease_token: str | None) -> bool:
    """Renew a cloud render lease; local single-host SQLite needs no lease."""
    if not _use_supabase():
        return True
    from .supabase_render_queue import renew_job_lease as renew_cloud
    return renew_cloud(job_id, lease_token or "")


def claim_next_job():
    if _use_supabase():
        from .supabase_render_queue import claim_next_job as claim_cloud
        return claim_cloud()
    with _connection() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("""
            SELECT job_id, payload, attempts FROM render_jobs
            WHERE status='queued' ORDER BY created_at LIMIT 1
        """).fetchone()
        if row is None:
            db.commit()
            return None
        db.execute("""
            UPDATE render_jobs SET status='processing', progress=1,
                message='Render worker started.', attempts=attempts+1, updated_at=?
            WHERE job_id=? AND status='queued'
        """, (time.time(), row["job_id"]))
        db.commit()
        return {"job_id": row["job_id"], "payload": json.loads(row["payload"]), "attempts": row["attempts"] + 1}


def retry_job(job_id: str, user_id: str | None = None):
    if _use_supabase():
        from .supabase_render_queue import retry_job as retry_cloud
        return retry_cloud(job_id, user_id)
    with _connection() as db:
        cursor = db.execute("""
            UPDATE render_jobs SET status='queued', progress=0,
                message='Render queued for retry.', output_url=NULL,
                file_size_bytes=NULL, duration_seconds=NULL, updated_at=?
            WHERE job_id=? AND status='failed' AND attempts < ? AND (? IS NULL OR owner_id=?)
        """, (time.time(), job_id, settings.render_max_attempts, user_id, user_id))
        if cursor.rowcount != 1:
            return False
    return True
