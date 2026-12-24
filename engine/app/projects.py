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
                owner_id TEXT,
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
        columns = {row["name"] for row in db.execute("PRAGMA table_info(projects)").fetchall()}
        if "owner_id" not in columns:
            db.execute("ALTER TABLE projects ADD COLUMN owner_id TEXT")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_owner_updated ON projects(owner_id, updated_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_projects_updated ON projects(updated_at DESC)")
        db.execute("CREATE INDEX IF NOT EXISTS idx_assets_project ON project_assets(project_id, created_at)")



def project_owned_by(project_id: str, user_id: str) -> bool:
    """Return true only for projects explicitly owned by the authenticated account."""
    if settings.project_backend == "supabase":
        try:
            from .supabase_database import get_project as get_cloud_project
            get_cloud_project(project_id, user_id)
            return True
        except (FileNotFoundError, RuntimeError, ValueError):
            return False
    with _db() as db:
        return db.execute(
            "SELECT 1 FROM projects WHERE project_id=? AND owner_id=?",
            (project_id, user_id),
        ).fetchone() is not None


def _project(row):
    item = dict(row)
    item["data"] = json.loads(item["data"])
    return item


def create_project(payload: dict, user_id: str):
    now = time.time()
    project_id = uuid.uuid4().hex
    with _db() as db:
        db.execute("""
            INSERT INTO projects(project_id,owner_id,title,description,genre,format,status,data,created_at,updated_at)
            VALUES(?,?,?,?,?,?,'development',?,?,?)
        """, (
            project_id, user_id, payload["title"], payload.get("description", ""),
            payload.get("genre", "Drama"), payload.get("format", "Feature film"),
            json.dumps(payload.get("data", {})), now, now,
        ))
        row = db.execute("SELECT * FROM projects WHERE project_id=?", (project_id,)).fetchone()
    return _project(row)


def list_projects(user_id: str):
    with _db() as db:
        rows = db.execute("SELECT * FROM projects WHERE owner_id=? ORDER BY updated_at DESC", (user_id,)).fetchall()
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


def initialize_continuity():
    with _db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS continuity_facts (
                fact_id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                entity_type TEXT NOT NULL,
                name TEXT NOT NULL,
                canonical_description TEXT NOT NULL,
                attributes TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL DEFAULT 'canon',
                source TEXT NOT NULL DEFAULT 'manual',
                created_at REAL NOT NULL,
                updated_at REAL NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE
            )
        """)
        db.execute("CREATE INDEX IF NOT EXISTS idx_continuity_project ON continuity_facts(project_id, status, entity_type)")


def _fact(row):
    item = dict(row)
    item["attributes"] = json.loads(item["attributes"])
    return item


def list_continuity_facts(project_id: str, status: str | None = None):
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        if status:
            rows = db.execute("SELECT * FROM continuity_facts WHERE project_id=? AND status=? ORDER BY entity_type,name", (project_id,status)).fetchall()
        else:
            rows = db.execute("SELECT * FROM continuity_facts WHERE project_id=? ORDER BY entity_type,name", (project_id,)).fetchall()
    return [_fact(row) for row in rows]


def create_continuity_fact(project_id: str, payload: dict):
    now = time.time()
    fact_id = uuid.uuid4().hex
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?", (project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        duplicate = db.execute(
            "SELECT fact_id FROM continuity_facts WHERE project_id=? AND entity_type=? AND lower(name)=lower(?) AND status!='retired'",
            (project_id,payload["entity_type"],payload["name"]),
        ).fetchone()
        if duplicate:
            raise ValueError("An active continuity entry with this type and name already exists. Update the existing entry instead.")
        db.execute("""
            INSERT INTO continuity_facts(fact_id,project_id,entity_type,name,canonical_description,attributes,status,source,created_at,updated_at)
            VALUES(?,?,?,?,?,?,?,?,?,?)
        """, (fact_id,project_id,payload["entity_type"],payload["name"],payload["canonical_description"],json.dumps(payload.get("attributes",{})),payload.get("status","canon"),payload.get("source","manual"),now,now))
        row=db.execute("SELECT * FROM continuity_facts WHERE fact_id=?",(fact_id,)).fetchone()
    return _fact(row)


def update_continuity_fact(project_id: str, fact_id: str, payload: dict):
    allowed={"entity_type","name","canonical_description","attributes","status","source"}
    fields={k:v for k,v in payload.items() if k in allowed and v is not None}
    if not fields:
        return next((f for f in list_continuity_facts(project_id) if f["fact_id"]==fact_id),None)
    if "attributes" in fields: fields["attributes"]=json.dumps(fields["attributes"])
    fields["updated_at"]=time.time()
    assignments=", ".join(f"{key}=?" for key in fields)
    with _db() as db:
        cursor=db.execute(f"UPDATE continuity_facts SET {assignments} WHERE project_id=? AND fact_id=?",[ *fields.values(),project_id,fact_id])
        if cursor.rowcount != 1: raise FileNotFoundError("Continuity fact not found.")
        row=db.execute("SELECT * FROM continuity_facts WHERE fact_id=?",(fact_id,)).fetchone()
    return _fact(row)


def delete_continuity_fact(project_id: str, fact_id: str):
    with _db() as db:
        cursor=db.execute("DELETE FROM continuity_facts WHERE project_id=? AND fact_id=?",(project_id,fact_id))
        if cursor.rowcount != 1: raise FileNotFoundError("Continuity fact not found.")
    return {"fact_id":fact_id,"deleted":True}


def continuity_context(project_id: str):
    facts=list_continuity_facts(project_id,status="canon")
    return {
        "canonical_facts": facts,
        "continuity_instructions": [
            "Treat canonical continuity facts as authoritative unless a deliberate, explicitly approved story change overrides them.",
            "Do not silently change character identity, costume, prop ownership, location geography, chronology or established world rules.",
            "If a new request conflicts with canon, flag the conflict and propose a resolution instead of silently rewriting established facts.",
            "Distinguish confirmed canon from proposed or retired information."
        ]
    }
