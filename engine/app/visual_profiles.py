"""Project-scoped visual identity profiles and comparison history."""
import json, sqlite3, time, uuid
from pathlib import Path
from contextlib import contextmanager
from .config import settings
from .visual_consistency import _resolve_media

DB_PATH=(Path(__file__).resolve().parent.parent / settings.project_db).resolve()

class VisualProfileError(ValueError): pass

@contextmanager
def _db():
    conn=sqlite3.connect(str(DB_PATH),timeout=30)
    conn.row_factory=sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def initialize_visual_profiles():
    with _db() as db:
        db.execute("""CREATE TABLE IF NOT EXISTS visual_identity_profiles(
          profile_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, entity_type TEXT NOT NULL,
          name TEXT NOT NULL, description TEXT NOT NULL DEFAULT '', reference_image_url TEXT NOT NULL,
          visual_attributes TEXT NOT NULL DEFAULT '{}', status TEXT NOT NULL DEFAULT 'active',
          version INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL, updated_at REAL NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_visual_profiles_project ON visual_identity_profiles(project_id,status,entity_type)")
        db.execute("""CREATE TABLE IF NOT EXISTS visual_identity_checks(
          check_id TEXT PRIMARY KEY, profile_id TEXT NOT NULL, project_id TEXT NOT NULL,
          candidate_image_url TEXT NOT NULL, similarity_score REAL NOT NULL, verdict TEXT NOT NULL,
          report TEXT NOT NULL, created_at REAL NOT NULL,
          FOREIGN KEY(profile_id) REFERENCES visual_identity_profiles(profile_id) ON DELETE CASCADE,
          FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_visual_checks_profile ON visual_identity_checks(profile_id,created_at DESC)")
        db.execute("""CREATE TABLE IF NOT EXISTS video_continuity_scans(
          scan_id TEXT PRIMARY KEY, project_id TEXT NOT NULL, video_url TEXT NOT NULL,
          overall_status TEXT NOT NULL, flagged_comparisons INTEGER NOT NULL,
          report TEXT NOT NULL, created_at REAL NOT NULL,
          FOREIGN KEY(project_id) REFERENCES projects(project_id) ON DELETE CASCADE)""")
        db.execute("CREATE INDEX IF NOT EXISTS idx_video_scans_project ON video_continuity_scans(project_id,created_at DESC)")

def _profile(row):
    item=dict(row); item["visual_attributes"]=json.loads(item["visual_attributes"]); return item

def list_visual_profiles(project_id):
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone(): raise FileNotFoundError("Project not found.")
        rows=db.execute("SELECT * FROM visual_identity_profiles WHERE project_id=? ORDER BY entity_type,name",(project_id,)).fetchall()
    return [_profile(x) for x in rows]

def create_visual_profile(project_id,payload):
    _resolve_media(payload["reference_image_url"])
    now=time.time(); profile_id=uuid.uuid4().hex
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone(): raise FileNotFoundError("Project not found.")
        exists=db.execute("SELECT 1 FROM visual_identity_profiles WHERE project_id=? AND entity_type=? AND lower(name)=lower(?) AND status='active'",(project_id,payload["entity_type"],payload["name"])).fetchone()
        if exists: raise VisualProfileError("An active identity profile with this type and name already exists.")
        db.execute("""INSERT INTO visual_identity_profiles(profile_id,project_id,entity_type,name,description,reference_image_url,visual_attributes,status,version,created_at,updated_at)
          VALUES(?,?,?,?,?,?,?,'active',1,?,?)""",(profile_id,project_id,payload["entity_type"],payload["name"],payload.get("description",""),payload["reference_image_url"],json.dumps(payload.get("visual_attributes",{})),now,now))
        row=db.execute("SELECT * FROM visual_identity_profiles WHERE profile_id=?",(profile_id,)).fetchone()
    return _profile(row)

def get_visual_profile(project_id,profile_id):
    with _db() as db:
        row=db.execute("SELECT * FROM visual_identity_profiles WHERE project_id=? AND profile_id=?",(project_id,profile_id)).fetchone()
    if row is None: raise FileNotFoundError("Visual identity profile not found.")
    return _profile(row)

def update_visual_profile(project_id,profile_id,payload):
    allowed={"name","description","reference_image_url","visual_attributes","status"}
    fields={k:v for k,v in payload.items() if k in allowed and v is not None}
    if "reference_image_url" in fields: _resolve_media(fields["reference_image_url"])
    if "visual_attributes" in fields: fields["visual_attributes"]=json.dumps(fields["visual_attributes"])
    with _db() as db:
        row=db.execute("SELECT * FROM visual_identity_profiles WHERE project_id=? AND profile_id=?",(project_id,profile_id)).fetchone()
        if row is None: raise FileNotFoundError("Visual identity profile not found.")
        if not fields: return _profile(row)
        assignments=", ".join(f"{k}=?" for k in fields)
        db.execute(f"UPDATE visual_identity_profiles SET {assignments},version=version+1,updated_at=? WHERE project_id=? AND profile_id=?",
          [*fields.values(),time.time(),project_id,profile_id])
        updated=db.execute("SELECT * FROM visual_identity_profiles WHERE profile_id=?",(profile_id,)).fetchone()
    return _profile(updated)

def delete_visual_profile(project_id,profile_id):
    with _db() as db:
        cur=db.execute("DELETE FROM visual_identity_profiles WHERE project_id=? AND profile_id=?",(project_id,profile_id))
        if cur.rowcount!=1: raise FileNotFoundError("Visual identity profile not found.")
    return {"profile_id":profile_id,"deleted":True}

def save_visual_check(project_id,profile_id,candidate_url,report):
    now=time.time(); check_id=uuid.uuid4().hex
    with _db() as db:
        db.execute("""INSERT INTO visual_identity_checks(check_id,profile_id,project_id,candidate_image_url,similarity_score,verdict,report,created_at)
          VALUES(?,?,?,?,?,?,?,?)""",(check_id,profile_id,project_id,candidate_url,report["similarity_score"],report["verdict"],json.dumps(report),now))
    return {"check_id":check_id,"profile_id":profile_id,"project_id":project_id,"candidate_image_url":candidate_url,"similarity_score":report["similarity_score"],"verdict":report["verdict"],"report":report,"created_at":now}

def list_visual_checks(project_id,profile_id=None):
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone(): raise FileNotFoundError("Project not found.")
        if profile_id:
            rows=db.execute("SELECT * FROM visual_identity_checks WHERE project_id=? AND profile_id=? ORDER BY created_at DESC LIMIT 100",(project_id,profile_id)).fetchall()
        else:
            rows=db.execute("SELECT * FROM visual_identity_checks WHERE project_id=? ORDER BY created_at DESC LIMIT 100",(project_id,)).fetchall()
    return [{**dict(x),"report":json.loads(x["report"])} for x in rows]


def visual_identity_context(project_id):
    profiles=[p for p in list_visual_profiles(project_id) if p["status"]=="active"]
    return {
        "canonical_visual_profiles": profiles,
        "visual_identity_instructions": [
            "Treat each active visual identity profile as the canonical appearance reference for its named entity.",
            "Preserve the listed visual attributes and reference image identity across shots; do not invent costume, hairstyle, age cues, markings, props or silhouette changes.",
            "If a requested shot conflicts with a canonical profile, explain the conflict and request an explicit approved update.",
            "A textual prompt cannot guarantee image or video identity. Use the profile reference image as a visual input where the generation provider supports it."
        ]
    }


def save_video_continuity_scan(project_id, report):
    now=time.time()
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        db.execute("""INSERT INTO video_continuity_scans(scan_id,project_id,video_url,overall_status,flagged_comparisons,report,created_at)
          VALUES(?,?,?,?,?,?,?)""",(report["scan_id"],project_id,report["video_url"],report["overall_status"],report["flagged_comparisons"],json.dumps(report),now))
    return {"scan_id":report["scan_id"],"project_id":project_id,"overall_status":report["overall_status"],"flagged_comparisons":report["flagged_comparisons"],"created_at":now,"report":report}

def list_video_continuity_scans(project_id):
    with _db() as db:
        if not db.execute("SELECT 1 FROM projects WHERE project_id=?",(project_id,)).fetchone():
            raise FileNotFoundError("Project not found.")
        rows=db.execute("SELECT * FROM video_continuity_scans WHERE project_id=? ORDER BY created_at DESC LIMIT 50",(project_id,)).fetchall()
    return [{**dict(row),"report":json.loads(row["report"])} for row in rows]


def get_video_continuity_scan(project_id, scan_id):
    with _db() as db:
        row = db.execute(
            "SELECT * FROM video_continuity_scans WHERE project_id=? AND scan_id=?",
            (project_id, scan_id)
        ).fetchone()
    if row is None:
        raise FileNotFoundError("Video continuity scan not found for this project.")
    item = dict(row)
    item["report"] = json.loads(item["report"])
    return item
