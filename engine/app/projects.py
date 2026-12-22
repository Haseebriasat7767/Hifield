"""Persistent project and asset catalog for Hifield.

SQLite single-host foundation. Project records and asset metadata survive browser
refreshes and backend restarts; media bytes remain in the existing media directory.
"""
import json
import sqlite3
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from .config import settings

DB_PATH = (Path(__file__).resolve().parent.parent / settings.project_db).resolve()
DB_PATH.parent.mkdir(parents=True, exist_ok=True)


@contextmanager
def _db():
    conn = sqlite3.connect(str(DB_PATH), timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def initialize_projects():
    with _db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS projects (
                project_id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                genre TEXT NOT NULL DEFAULT 'Drama',
                format TEXT NOT NULL DEFAULT 'Feature film',
                status TEXT NOT NULL DEFAULT 'development',
                data TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS project_assets (
                asset_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                asset_type TEXT NOT NULL,
                name TEXT NOT NULL,
                media_url TEXT NOT NULL DEFAULT '',
                metadata TEXT NOT NULL DEFAULT '{}',
                created_at REAL NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_updated ON projects(updated_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_project ON project_assets(project_id, created_at)")


def _project(row):
    item = dict(row)
    item["data"] = json.loads(item["data"])
    return item


def create_project(payload: dict):
    now = time.time()
    project_id = uuid.uuid4().hex
    with _db() as db:
        db.execute("""
            INSERT INTO projects(project_id,title,description,genre,format,status,data,created_at,updated_at)
            VALUES(?,?,?,?,?,'development',?,?,?)
        """, (
            project_id, payload["title"], payload.get("description", ""),
            payload.get("genre", "Drama"), payload.get("format", "Feature film"),
            json.dumps(payload.get("data", {})), now, now,
        ))
        row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
    return _project(row)


def list_projects():
    with _db() as db:
        rows = db.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
    return [_project(row) for row in rows]


def get_project(project_id: str):
    with _db() as db:
        row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
    if row is None:
        raise FileNotFoundError("Project not found.")
    return _project(row)


def update_project(project_id: str, payload: dict):
    allowed = {"title", "description", "genre", "format", "status", "data"}
    fields = {key: value for key, value in payload.items() if key in allowed and value is not None}
    if not fields:
        return get_project(project_id)
    if "data" in fields:
        fields["data"] = json.dumps(fields["data"])
    fields["updated_at"] = time.time()
    assignments = ", ".join(f"{key}=?" for key in fields)
    with _db() as db:
        cursor = db.execute(
            f"UPDATE projects SET {assignments} WHERE project_id=?",
            [*fields.values(), project_id],
        )
        if cursor.rowcount != 1:
            raise FileNotFoundError("Project not found.")
        row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
    return _project(row)


def delete_project(project_id: str):
    with _db() as db:
        db.execute("PRAGMA foreign_keys=ON")
        cursor = db.execute("DELETE FROM projects WHERE project_id=?", (project_id,))
        if cursor.rowcount != 1:
            raise FileNotFoundError("Project not found.")
    return {"project_id": project_id, "deleted": True}


def add_asset(project_id: str, payload: dict):
    now = time.time()
    asset_id = uuid.uuid4().hex
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        db.execute("""
            INSERT INTO project_assets(asset_id,project_id,asset_type,name,media_url,metadata,created_at)
            VALUES(?,?,?,?,?,?,?)
        """, (
            asset_id, project_id, payload["asset_type"], payload["name"],
            payload.get("media_url", ""), json.dumps(payload.get("metadata", {})), now,
        ))
        row = db.execute("SELECT * FROM project_assets WHERE asset_id=?", (asset_id,)).fetchone()
    return _asset(row)


def _asset(row):
    item = dict(row)
    item["metadata"] = json.loads(item["metadata"])
    return item


def list_assets(project_id: str):
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        rows = db.execute(
            "SELECT * FROM project_assets WHERE project_id=? ORDER BY created_at DESC",
            (project_id,),
        ).fetchall()
    return [_asset(row) for row in rows]


def get_workspace(project_id: str):
    project = get_project(project_id)
    return project.get("data", {}).get("workspace", {})


def save_workspace(project_id: str, workspace: dict):
    project = get_project(project_id)
    data = project.get("data", {})
    data["workspace"] = workspace
    return update_project(project_id, {"data": data})
