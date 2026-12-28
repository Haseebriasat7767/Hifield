"""Platform foundations: accounts, routing, metering, pipeline planning, jobs and object storage."""
from __future__ import annotations
import hashlib, hmac, json, os, secrets, sqlite3, time, uuid, base64
from urllib.parse import urlsplit
from pathlib import Path
from typing import Literal
from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel, Field
from .config import settings
from .provider_gateway import describe_routes
from .orchestrator import build_orchestration_plan, build_shot_job_payloads
from .film_assembly import inspect_plan_jobs, build_plan_edl
from .film_director import build_director_report
from .director_cuts import build_director_cut_versions
from .final_cut_director import build_final_cut_report
from .semantic_film_understanding import build_film_semantic_report
from .story_intelligence import build_story_intelligence_report
from .script_film_verification import build_script_verification_report
from .character_reconstruction import build_reconstruction_brief, reconstruction_capabilities
from .meshy_adapter import submit_image_to_3d, submit_multi_image_to_3d, get_image_to_3d_task, submit_rigging, get_rigging_task, download_generated_glb, MeshyError
from .render import submit_render, get_render_status, RenderError
from .quality_supervisor import inspect_plan_quality, _source_manifest, QualityReviewError
from .repair_intelligence import build_repair_tasks, build_script_repair_tasks
from .video_continuity import evaluate_replacement_video, VideoContinuityError
from .rig_compatibility import inspect_glb_rig, retarget_choreography, RigCompatibilityError
from .audio_visual_sync import build_audio_visual_sync_report
from .audio_visual_correction import build_sync_correction_plan
from .lip_sync_verification import analyze_lip_sync_video
from .lip_sync_correction import build_lip_sync_correction_plan
from .reactive_choreography import build_reactive_choreography, ReactiveChoreographyError
from .actor_animation_export import build_actor_animation_package, ActorAnimationError
from .release_readiness import build_release_readiness

router = APIRouter(prefix="/api/v1/platform", tags=["platform"])
DB = Path(__file__).resolve().parent.parent / "generated" / "platform.sqlite3"
DB.parent.mkdir(parents=True, exist_ok=True)
TOKEN_SECRET = os.getenv("HIFIELD_AUTH_SECRET", "")
WORKER_SECRET = os.getenv("HIFIELD_WORKER_SECRET", "")

def db():
    conn=sqlite3.connect(DB,timeout=20); conn.row_factory=sqlite3.Row; return conn

def _audit_event(actor_user_id: str | None, action: str, resource_type: str,
                 resource_id: str | None = None, metadata: dict | None = None) -> None:
    """Persist security-relevant events without credentials, tokens or signed URLs."""
    with db() as c:
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) "
            "VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex, actor_user_id, action, resource_type, resource_id,
             time.time(), json.dumps(metadata or {}, separators=(",", ":"))[:4000]),
        )

def init_platform():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY,email TEXT UNIQUE NOT NULL,password_hash TEXT NOT NULL,created_at REAL NOT NULL,role TEXT NOT NULL DEFAULT 'user');
        CREATE TABLE IF NOT EXISTS security_audit_events(id TEXT PRIMARY KEY,actor_user_id TEXT,action TEXT NOT NULL,resource_type TEXT NOT NULL,resource_id TEXT,created_at REAL NOT NULL,metadata_json TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS storage_assets(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,object_key TEXT NOT NULL UNIQUE,filename TEXT NOT NULL,content_type TEXT NOT NULL,size_bytes INTEGER NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,uploaded_at REAL,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS idx_storage_assets_owner ON storage_assets(user_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_security_audit_actor_time ON security_audit_events(actor_user_id,created_at);
        CREATE TRIGGER IF NOT EXISTS security_audit_events_no_update BEFORE UPDATE ON security_audit_events BEGIN SELECT RAISE(ABORT,'security audit events are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS security_audit_events_no_delete BEFORE DELETE ON security_audit_events BEGIN SELECT RAISE(ABORT,'security audit events are append-only'); END;
        CREATE TABLE IF NOT EXISTS auth_sessions(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,family_id TEXT,created_at REAL NOT NULL,expires_at REAL NOT NULL,revoked_at REAL,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS auth_refresh_tokens(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,family_id TEXT NOT NULL,token_hash TEXT NOT NULL UNIQUE,created_at REAL NOT NULL,expires_at REAL NOT NULL,used_at REAL,revoked_at REAL,replaced_by_id TEXT,FOREIGN KEY(user_id) REFERENCES users(id) ON DELETE CASCADE);
        CREATE INDEX IF NOT EXISTS idx_auth_refresh_user ON auth_refresh_tokens(user_id,expires_at);
        CREATE INDEX IF NOT EXISTS idx_auth_refresh_family ON auth_refresh_tokens(family_id,revoked_at);
        CREATE INDEX IF NOT EXISTS idx_auth_sessions_user ON auth_sessions(user_id,expires_at);
        CREATE TABLE IF NOT EXISTS usage(id TEXT PRIMARY KEY,user_id TEXT,project_id TEXT,task TEXT NOT NULL,provider TEXT NOT NULL,model TEXT NOT NULL,units REAL NOT NULL,unit_type TEXT NOT NULL,cost_usd REAL NOT NULL,credits REAL NOT NULL,created_at REAL NOT NULL,metadata TEXT NOT NULL DEFAULT '{}');
        CREATE TABLE IF NOT EXISTS jobs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,kind TEXT NOT NULL,payload TEXT NOT NULL,status TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,created_at REAL NOT NULL,updated_at REAL NOT NULL,lease_until REAL,result TEXT,error TEXT,lease_token TEXT);
        CREATE INDEX IF NOT EXISTS idx_usage_user ON usage(user_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_jobs_status ON jobs(status,created_at);
        CREATE TABLE IF NOT EXISTS plan_audio_assets(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,kind TEXT NOT NULL,asset_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_audio ON plan_audio_assets(user_id,plan_id,kind);
        CREATE TABLE IF NOT EXISTS plan_dialogue_animations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,animation_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_dialogue_animations ON plan_dialogue_animations(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_dialogue_acting(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,acting_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_audio_visual_sync(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL,status TEXT NOT NULL DEFAULT 'awaiting_human_approval',approved_by TEXT,approval_note TEXT);
        CREATE INDEX IF NOT EXISTS idx_plan_audio_visual_sync ON plan_audio_visual_sync(user_id,plan_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_plan_dialogue_acting ON plan_dialogue_acting(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_visual_lip_sync_reports(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,shot_id TEXT NOT NULL,dialogue_asset_id TEXT NOT NULL,report_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_visual_lip_sync_reports ON plan_visual_lip_sync_reports(user_id,plan_id,shot_id,dialogue_asset_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_visual_lip_sync_corrections(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,shot_id TEXT NOT NULL,dialogue_asset_id TEXT NOT NULL,correction_json TEXT NOT NULL,source_manifest TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,approved_at REAL,approval_note TEXT);
        CREATE INDEX IF NOT EXISTS idx_plan_visual_lip_sync_corrections ON plan_visual_lip_sync_corrections(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_identity_refs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,profile_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_identity_refs ON plan_identity_refs(user_id,plan_id);
        CREATE TABLE IF NOT EXISTS plan_continuity_reviews(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,approved_by TEXT,approval_note TEXT);
        CREATE TABLE IF NOT EXISTS plan_quality_reviews(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,approved_by TEXT,approval_note TEXT);
        CREATE TABLE IF NOT EXISTS plan_repair_tasks(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,task_json TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_director_reviews(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,status TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,approved_by TEXT,approval_note TEXT);
        CREATE INDEX IF NOT EXISTS idx_plan_director_reviews ON plan_director_reviews(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_director_cuts(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,version_id TEXT NOT NULL,cut_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL,UNIQUE(user_id,plan_id,version_id));
        CREATE INDEX IF NOT EXISTS idx_plan_director_cuts ON plan_director_cuts(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_semantic_reviews(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_semantic_reviews ON plan_semantic_reviews(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_story_intelligence(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_story_intelligence ON plan_story_intelligence(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS plan_script_verifications(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_reactive_choreography(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_actor_animation_exports(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,package_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS plan_final_cut_reviews(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,plan_id TEXT NOT NULL,report_json TEXT NOT NULL,source_manifest TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS idx_plan_reactive_choreography ON plan_reactive_choreography(user_id,plan_id,created_at);
        CREATE TABLE IF NOT EXISTS character_reconstruction_briefs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,report_json TEXT NOT NULL,created_at REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS character_reconstruction_generations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,brief_id TEXT NOT NULL,provider_task_id TEXT NOT NULL,model TEXT NOT NULL,status TEXT NOT NULL,generation_json TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,UNIQUE(user_id,provider_task_id));
        CREATE INDEX IF NOT EXISTS idx_character_generations_user ON character_reconstruction_generations(user_id,created_at);
        CREATE TABLE IF NOT EXISTS character_rig_generations(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,generation_id TEXT NOT NULL,provider_task_id TEXT NOT NULL,status TEXT NOT NULL,generation_json TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,UNIQUE(user_id,provider_task_id));
        CREATE INDEX IF NOT EXISTS idx_character_rigs_user ON character_rig_generations(user_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_plan_script_verifications ON plan_script_verifications(user_id,plan_id,created_at);
        CREATE INDEX IF NOT EXISTS idx_plan_repair_tasks ON plan_repair_tasks(user_id,plan_id,created_at);
        """)
        storage_columns = {row[1] for row in c.execute("PRAGMA table_info(storage_assets)").fetchall()}
        if "cleanup_previous_status" not in storage_columns:
            c.execute("ALTER TABLE storage_assets ADD COLUMN cleanup_previous_status TEXT")
        session_columns = {row[1] for row in c.execute("PRAGMA table_info(auth_sessions)").fetchall()}
        if "family_id" not in session_columns:
            c.execute("ALTER TABLE auth_sessions ADD COLUMN family_id TEXT")
        job_columns = {row[1] for row in c.execute("PRAGMA table_info(jobs)").fetchall()}
        if "lease_token" not in job_columns:
            c.execute("ALTER TABLE jobs ADD COLUMN lease_token TEXT")
        # Add approval metadata safely when upgrading an installation created
        # during the first synchronization-engine rollout.
        sync_columns = {row[1] for row in c.execute("PRAGMA table_info(plan_audio_visual_sync)").fetchall()}
        for column, declaration in (
            ("status", "TEXT NOT NULL DEFAULT 'awaiting_human_approval'"),
            ("approved_by", "TEXT"),
            ("approval_note", "TEXT"),
        ):
            if column not in sync_columns:
                c.execute(f"ALTER TABLE plan_audio_visual_sync ADD COLUMN {column} {declaration}")

def _hash_password(password: str, salt: bytes | None = None) -> str:
    if len(password)<12: raise ValueError("Password must contain at least 12 characters.")
    salt=salt or secrets.token_bytes(16)
    return salt.hex()+"$"+hashlib.scrypt(password.encode(),salt=salt,n=2**14,r=8,p=1).hex()

def _verify_password(password: str, encoded: str) -> bool:
    try:
        salt_hex,digest_hex=encoded.split("$",1)
        return hmac.compare_digest(hashlib.scrypt(password.encode(),salt=bytes.fromhex(salt_hex),n=2**14,r=8,p=1).hex(),digest_hex)
    except (ValueError,TypeError): return False

def _supabase_auth_enabled() -> bool:
    backend = settings.auth_backend
    if backend not in {"sqlite", "supabase"}:
        raise HTTPException(503, "HIFIELD_AUTH_BACKEND must be sqlite or supabase.")
    if backend == "supabase" and not (getattr(settings, "supabase_url", "") and getattr(settings, "supabase_service_role_key", "")):
        raise HTTPException(503, "Supabase authentication requires SUPABASE_URL and a backend-only SUPABASE_SERVICE_ROLE_KEY.")
    return backend == "supabase"

def _supabase_platform_data_enabled() -> bool:
    backend = getattr(settings, "platform_data_backend", "sqlite")
    if backend not in {"sqlite", "supabase"}:
        raise HTTPException(503, "HIFIELD_PLATFORM_DATA_BACKEND must be sqlite or supabase.")
    if backend == "supabase" and getattr(settings, "auth_backend", "sqlite") != "supabase":
        raise HTTPException(503, "Supabase platform data requires HIFIELD_AUTH_BACKEND=supabase for durable account ownership.")
    if backend == "supabase" and not (getattr(settings, "supabase_url", "") and getattr(settings, "supabase_service_role_key", "")):
        raise HTTPException(503, "Supabase platform data requires SUPABASE_URL and a backend-only SUPABASE_SERVICE_ROLE_KEY.")
    return backend == "supabase"



def _save_plan_artifact(user_id: str, plan_id: str, artifact_type: str, artifact_id: str,
                       payload: dict, status: str, now: float) -> None:
    from . import supabase_platform_store as store
    store.save_plan_artifact(user_id, plan_id, artifact_type, artifact_id, payload, status, now)


def _latest_plan_artifact(user_id: str, plan_id: str, artifact_type: str):
    from . import supabase_platform_store as store
    return store.latest_plan_artifact(user_id, plan_id, artifact_type)


def _update_plan_artifact(user_id: str, plan_id: str, artifact_type: str, artifact_id: str,
                          payload: dict, status: str, now: float) -> bool:
    from . import supabase_platform_store as store
    return store.update_plan_artifact(user_id, plan_id, artifact_type, artifact_id, payload, status, now)


def _save_plan_record(user_id: str, plan_id: str, artifact_type: str, record_id: str,
                      payload: dict, status: str = "saved", now: float | None = None) -> None:
    _save_plan_artifact(user_id, plan_id, artifact_type, record_id, payload, status, now or time.time())


def _list_plan_records(user_id: str, plan_id: str, artifact_type: str) -> list[dict]:
    from . import supabase_platform_store as store
    return store.list_plan_artifact_rows(user_id, plan_id, artifact_type)


def _get_plan_record(user_id: str, plan_id: str, artifact_type: str, record_id: str):
    from . import supabase_platform_store as store
    return store.get_plan_artifact(user_id, plan_id, artifact_type, record_id)


def _delete_plan_record(user_id: str, plan_id: str, artifact_type: str, record_id: str) -> bool:
    from . import supabase_platform_store as store
    return store.delete_plan_artifact(user_id, plan_id, artifact_type, record_id)


def _replace_plan_records(user_id: str, plan_id: str, artifact_type: str,
                          records: list[dict], now: float | None = None) -> int:
    from . import supabase_platform_store as store
    return store.replace_plan_artifacts(user_id, plan_id, artifact_type, records, now or time.time())


_CHARACTER_RECORD_SCOPE = "__character_reconstruction__"

def _persist_character_media(user_id: str, media_url: str, asset_name: str,
                             content_type: str = "model/gltf-binary") -> dict:
    """Keep a private durable copy of generated character media when cloud storage is configured."""
    if not _supabase_platform_data_enabled() or not str(media_url or "").startswith("/media/"):
        return {"status": "local_only"}
    media_root = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
    local_path = (media_root / str(media_url)[len("/media/"):]).resolve()
    if media_root not in local_path.parents or not local_path.is_file():
        return {"status": "unavailable", "reason": "Generated local asset could not be resolved for cloud upload."}
    try:
        from .supabase_storage import upload_file
        uploaded = upload_file(user_id, "character-library", "characters/" + asset_name,
                                local_path, content_type)
        uri = "supabase-object://" + uploaded["key"]
        from .supabase_storage import create_signed_download_url_for_key
        signed_url = create_signed_download_url_for_key(uploaded["key"], expires_in=300)
        return {"status": "stored", "bucket": uploaded["bucket"], "key": uploaded["key"],
                "uri": uri, "storage_ref": uri, "url": signed_url}
    except Exception as exc:
        return {"status": "upload_failed", "reason": str(exc)[:300]}

def _audio_asset_rows(user_id: str, plan_id: str, kinds: set[str] | None = None) -> list[dict]:
    rows = _list_plan_records(user_id, plan_id, "audio_asset")
    rows += _list_plan_records(user_id, plan_id, "music_asset")
    rows += _list_plan_records(user_id, plan_id, "sfx_asset")
    result = []
    for row in rows:
        payload = dict(row.get("payload") or {})
        kind = payload.get("kind")
        if kinds is None or kind in kinds:
            result.append({"id": row["id"], "kind": kind, "asset_json": json.dumps(payload),
                           "created_at": row.get("created_at", 0), "payload": payload})
    return sorted(result, key=lambda item: (item["created_at"], item["id"]))


def _get_audio_asset(user_id: str, plan_id: str, asset_id: str, kinds: set[str] | None = None):
    for row in _audio_asset_rows(user_id, plan_id, kinds):
        if row["id"] == asset_id:
            return row
    return None


def _acting_rows(user_id: str, plan_id: str) -> list[dict]:
    return [{"id": row["id"], "acting_json": json.dumps(row.get("payload") or {}),
             "created_at": row.get("created_at", 0), "payload": row.get("payload") or {}}
            for row in _list_plan_records(user_id, plan_id, "dialogue_acting")]


def _animation_row(user_id: str, plan_id: str, animation_id: str):
    row = _get_plan_record(user_id, plan_id, "dialogue_animation", animation_id)
    if not row:
        return None
    return {"id": row["id"], "animation_json": json.dumps(row.get("payload") or {}),
            "payload": row.get("payload") or {}}


def _latest_record_row(user_id: str, plan_id: str, artifact_type: str):
    rows = _list_plan_records(user_id, plan_id, artifact_type)
    return rows[-1] if rows else None


def _issue_refresh_token(user_id: str, family_id: str | None = None) -> tuple[str, str]:
    family_id = family_id or uuid.uuid4().hex
    raw = secrets.token_urlsafe(48)
    now = int(time.time())
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        token_id = uuid.uuid4().hex
        store.create_refresh_token(token_id, user_id, family_id,
                                   hashlib.sha256(raw.encode()).hexdigest(), now, now + 30 * 86400)
        store.audit(user_id, "refresh_token.created", "auth_refresh_family", family_id, now)
        return raw, family_id
    with db() as c:
        c.execute(
            "INSERT INTO auth_refresh_tokens(id,user_id,family_id,token_hash,created_at,expires_at,used_at,revoked_at,replaced_by_id) "
            "VALUES(?,?,?,?,?,?,NULL,NULL,NULL)",
            (uuid.uuid4().hex,user_id,family_id,hashlib.sha256(raw.encode()).hexdigest(),now,now+30*86400),
        )
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex,user_id,"refresh_token.created","auth_refresh_family",family_id,now,"{}"),
        )
    return raw, family_id


def _token(user_id: str, role: str="user", family_id: str | None = None) -> str:
    if len(TOKEN_SECRET)<32: raise HTTPException(503,"Set HIFIELD_AUTH_SECRET to a random secret of at least 32 characters.")
    now = int(time.time())
    expires_at = now + 86400
    session_id = secrets.token_urlsafe(32)
    family_id = family_id or uuid.uuid4().hex
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        store.create_session(session_id, user_id, family_id, now, expires_at)
        store.audit(user_id, "session.created", "auth_session", session_id, now)
    else:
        with db() as c:
            c.execute(
                "INSERT INTO auth_sessions(id,user_id,family_id,created_at,expires_at,revoked_at) VALUES(?,?,?,?,?,NULL)",
                (session_id,user_id,family_id,now,expires_at),
            )
            c.execute(
                "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) "
                "VALUES(?,?,?,?,?,?,?)",
                (uuid.uuid4().hex,user_id,"session.created","auth_session",session_id,now,"{}"),
            )
    payload=json.dumps({"sub":user_id,"role":role,"sid":session_id,"exp":expires_at},separators=(",",":")).encode()
    body=base64.urlsafe_b64encode(payload).rstrip(b"=").decode()
    sig=hmac.new(TOKEN_SECRET.encode(),body.encode(),hashlib.sha256).hexdigest()
    return body+"."+sig


def current_user(authorization: str|None=Header(default=None)):
    if not authorization or not authorization.startswith("Bearer "): raise HTTPException(401,"Authentication required.")
    try:
        body,sig=authorization[7:].split(".",1)
        expected=hmac.new(TOKEN_SECRET.encode(),body.encode(),hashlib.sha256).hexdigest()
        if len(TOKEN_SECRET)<32 or not hmac.compare_digest(sig,expected): raise ValueError()
        payload=json.loads(base64.urlsafe_b64decode(body+"="*((4-len(body)%4)%4)))
        if payload["exp"]<time.time() or not payload.get("sid"): raise ValueError()
        if _supabase_auth_enabled():
            from . import supabase_auth_store as store
            user = store.current_user(payload["sub"], payload["sid"], time.time())
            if not user:
                raise ValueError()
            return user
        with db() as c:
            row=c.execute("SELECT id,email,role FROM users WHERE id=?",(payload["sub"],)).fetchone()
            session=c.execute(
                "SELECT id,family_id FROM auth_sessions WHERE id=? AND user_id=? AND revoked_at IS NULL AND expires_at>=?",
                (payload["sid"],payload["sub"],time.time()),
            ).fetchone()
            revoked_family = c.execute(
                "SELECT 1 FROM auth_refresh_tokens WHERE family_id=? AND revoked_at IS NOT NULL LIMIT 1",
                (session["family_id"],),
            ).fetchone() if session and session["family_id"] else None
        if not row or not session or revoked_family: raise ValueError()
        user=dict(row)
        user["_session_id"]=payload["sid"]
        user["_refresh_family_id"]=session["family_id"]
        return user
    except HTTPException:
        raise
    except Exception as exc:
        if _supabase_auth_enabled():
            raise HTTPException(503,"Durable authentication storage is temporarily unavailable.") from exc
        raise HTTPException(401,"Invalid or expired access token.")

class Register(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=12,max_length=256)
class Login(BaseModel):
    email:str=Field(min_length=5,max_length=254)
    password:str=Field(min_length=1,max_length=256)
class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=32, max_length=256)
class StorageUploadComplete(BaseModel):
    asset_id: str = Field(min_length=1, max_length=64)


class UsageRecord(BaseModel):
    task:str=Field(min_length=1,max_length=80)
    provider:str=Field(min_length=1,max_length=80)
    model:str=Field(min_length=1,max_length=160)
    units:float=Field(gt=0,le=1_000_000)
    unit_type:str=Field(default="credits",max_length=40)
    cost_usd:float|None=Field(default=None,ge=0,le=1_000_000)
    project_id:str|None=Field(default=None,max_length=100)
    metadata:dict=Field(default_factory=dict)
class JobCreate(BaseModel):
    kind:str=Field(min_length=1,max_length=80)
    payload:dict=Field(default_factory=dict)
class JobComplete(BaseModel):
    lease_token:str=Field(min_length=32,max_length=128)
    result:dict=Field(default_factory=dict)

class JobFailure(BaseModel):
    lease_token:str=Field(min_length=32,max_length=128)
    error:str=Field(min_length=1,max_length=2000)
    retry:bool=True
class JobWakeup(BaseModel):
    schema_version: int = Field(ge=1, le=1)
    type: Literal["job.wakeup"]
    job_id: str = Field(min_length=32, max_length=36)
    owner_id: str = Field(min_length=32, max_length=36)
    project_id: str = Field(min_length=32, max_length=36)
    created_at: str = Field(min_length=20, max_length=40)

class SceneShotRequest(BaseModel):
    scene_id:str=Field(min_length=1,max_length=100)
    scene_text:str=Field(min_length=20,max_length=12000)
    shot_count:int=Field(default=6,ge=1,le=30)
    visual_style:str=Field(default="cinematic realism",max_length=120)
    fps:int=Field(default=24,ge=12,le=60)
class OrchestratorScene(BaseModel):
    scene_id: str = Field(min_length=1, max_length=100)
    scene_text: str = Field(min_length=20, max_length=8000)
    characters: list[str] = Field(default_factory=list, max_length=30)
    location: str = Field(default="", max_length=240)

class OrchestratorRequest(BaseModel):
    title: str = Field(default="Hifield Film", min_length=1, max_length=160)
    project_id: str | None = Field(default=None, max_length=100)
    brief: dict = Field(default_factory=dict)
    visual_style: str = Field(default="cinematic naturalism", max_length=160)
    target_runtime_seconds: int = Field(default=300, ge=10, le=14400)
    scenes: list[OrchestratorScene] = Field(min_length=1, max_length=20)
    character_bible: dict = Field(default_factory=dict)
    world_bible: dict = Field(default_factory=dict)
    continuity_facts: list[dict] = Field(default_factory=list, max_length=200)

class DialogueLine(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    character: str = Field(default="Narrator", max_length=120)
    voice: str = Field(default="alloy", max_length=80)
    instructions: str = Field(default="Natural cinematic dialogue delivery.", max_length=1000)
    start: float = Field(default=0, ge=0, le=36000)
    duration: float | None = Field(default=None, gt=0, le=3600)

class DialogueBatchRequest(BaseModel):
    lines: list[DialogueLine] = Field(min_length=1, max_length=40)

class DialogueCorrectionRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    character: str = Field(default="Narrator", min_length=1, max_length=120)
    voice: str = Field(default="alloy", min_length=1, max_length=80)
    instructions: str = Field(default="Natural cinematic dialogue delivery.", max_length=1000)
    emotion: Literal["neutral", "happy", "sad", "angry", "fearful", "surprised"] = "neutral"
    delivery: Literal["whisper", "natural", "restrained", "projected", "shout", "singing", "urgent"] = "natural"
    start: float | None = Field(default=None, ge=0, le=36000)
    replaces_asset_id: str | None = Field(default=None, max_length=100)


class DialogueCorrectionApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)
    acknowledge_unsynced: bool = False

class ActingPerformanceRequest(BaseModel):
    emotion: Literal["neutral", "happy", "sad", "angry", "fearful", "surprised", "disgusted", "contempt"] | None = None
    delivery: Literal["whisper", "natural", "restrained", "projected", "shout", "singing", "urgent"] | None = None
    fps: Literal[12, 24, 30] = 24
    performance_style: Literal["conversational", "confident", "restrained", "emphatic", "storytelling"] | None = None
    acting_intensity: float | None = Field(default=None, ge=0.25, le=1.5)
    emotion_beats: list[dict] = Field(default_factory=list, max_length=40)
    character_profile: dict = Field(default_factory=dict)



class VisualLipSyncRequest(BaseModel):
    dialogue_asset_id: str
    sample_fps: float = Field(default=2.0, ge=0.5, le=4.0)
    tolerance_seconds: float = Field(default=0.22, ge=0.05, le=1.0)


class LipSyncCorrectionRequest(BaseModel):
    dialogue_asset_id: str
    manual_offset_seconds: float | None = Field(default=None, ge=-1.5, le=1.5)


class LipSyncCorrectionApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)


class AudioVisualSyncRequest(BaseModel):
    tolerance_seconds: float = Field(default=0.12, ge=0.02, le=1.0)


class AudioVisualSyncApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)
    acknowledge_flags: bool = False


def account_media_reference_allowed(url: str, user_id: str) -> bool:
    """Allow local character media references only inside the caller's private namespace."""
    value = str(url or "")
    if not value.startswith("/media/") or any(token in value for token in ("?", "#", "%", "\\")):
        return False
    parts = value.split("/")
    safe_user = "".join(ch for ch in str(user_id) if ch.isalnum() or ch in "-_")[:80] or "user"
    if len(parts) < 5 or parts[1:3] != ["media", "characters"] or parts[3] != safe_user:
        return False
    return all(part and part not in {".", ".."} and all(ch.isalnum() or ch in "-_." for ch in part)
               for part in parts[3:])



def account_media_url_owned(url: str, user_id: str) -> bool:
    """Prove a local media URL belongs to the requesting account before reuse."""
    value = str(url or "")
    if value.startswith("supabase-object://"):
        key = value[len("supabase-object://"):]
        parts = key.split("/", 2)
        if len(parts) != 3 or parts[0] != str(user_id):
            return False
        try:
            from .supabase_storage import object_key
            object_key(parts[0], parts[1], parts[2])
        except (ImportError, ValueError):
            return False
        # These namespaces are generated exclusively by the authenticated
        # account's server-side media pipeline. Their owner prefix is the
        # authorization boundary; no client-supplied project lookup is used.
        if parts[1] in {"audio", "images", "character-library", "render-artifacts"}:
            return True
        from .projects import project_owned_by
        if not project_owned_by(parts[1], user_id):
            return False
        try:
            from .config import settings
            if settings.project_backend == "supabase":
                from .supabase_database import list_assets
                assets = list_assets(parts[1], user_id)
            else:
                from .projects import list_assets
                assets = list_assets(parts[1])
            return any(
                asset.get("media_url") == value and
                (asset.get("metadata") or {}).get("scan_status") == "available"
                for asset in assets
            )
        except Exception:
            return False
    try:
        parsed = urlsplit(value)
    except ValueError:
        return False
    if parsed.scheme == "https" and parsed.query and not parsed.fragment and not parsed.username and not parsed.password:
        try:
            from .config import settings
            configured = urlsplit(settings.supabase_url)
            allowed_hosts = {configured.hostname or ""}
            if (configured.hostname or "").endswith(".supabase.co"):
                allowed_hosts.add((configured.hostname or "").replace(".supabase.co", ".storage.supabase.co"))
            prefix = f"/storage/v1/object/sign/{settings.supabase_storage_bucket}/"
            if parsed.hostname not in allowed_hosts or not parsed.path.startswith(prefix):
                return False
            key = parsed.path[len(prefix):]
            parts = key.split("/", 2)
            if len(parts) != 3 or parts[0] != str(user_id) or parts[1] not in {"audio", "images", "character-library", "render-artifacts"}:
                return False
            from .supabase_storage import object_key
            return object_key(parts[0], parts[1], parts[2]) == key
        except Exception:
            return False
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or
        "%" in parsed.path or "\\" in parsed.path or not parsed.path.startswith("/media/")):
        return False
    parts = parsed.path.split("/")
    if len(parts) < 4 or parts[0] != "" or parts[1] != "media" or any(
        not part or part in {".", ".."} or not all(ch.isalnum() or ch in "-_." for ch in part)
        for part in parts[2:]
    ):
        return False
    namespace = parts[2]
    if namespace == "characters":
        return account_media_reference_allowed(value, user_id)
    if namespace == "videos" and len(parts) == 4 and parts[3].endswith(".mp4"):
        from .video import video_job_owned_by
        return bool(video_job_owned_by(parts[3][:-4], user_id))
    if namespace == "renders" and len(parts) == 4 and parts[3].endswith(".mp4"):
        from .render_queue import get_job
        try:
            get_job(parts[3][:-4], user_id)
            return True
        except FileNotFoundError:
            return False
    project_namespaces = {
        "facial_animations", "performance_director", "action_blocking",
        "choreography", "interaction_solves", "camera_paths",
        "rig_manifests", "character_meshes",
    }
    if namespace in project_namespaces and len(parts) >= 5:
        from .projects import project_owned_by
        return bool(project_owned_by(parts[3], user_id))
    return False


def approved_character_reference_url(url: str) -> bool:
    """Allow remote provider references only on explicitly configured HTTPS hosts."""
    try:
        parsed = urlsplit(str(url or ""))
        if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
            return False
        if parsed.port not in (None, 443) or parsed.fragment or parsed.query:
            return False
        host = parsed.hostname.rstrip(".").lower()
        configured = {
            item.strip().lower().rstrip(".")
            for item in os.getenv("HIFIELD_CHARACTER_REFERENCE_HOSTS", "").split(",")
            if item.strip()
        }
        public_host = urlsplit(settings.public_base_url).hostname if settings.public_base_url else None
        if public_host:
            configured.add(public_host.lower().rstrip("."))
        return bool(host and host in configured)
    except (TypeError, ValueError):
        return False


class CharacterReconstructionRequest(BaseModel):
    character_name: str = Field(min_length=1, max_length=120)
    references: list[dict] = Field(min_length=1, max_length=12)
    identity_profile: dict = Field(default_factory=dict)
    target: Literal["rigged_glb", "blend", "static_glb"] = "rigged_glb"
    style: Literal["cinematic_stylized", "realistic", "toon", "photorealistic"] = "cinematic_stylized"


class CharacterGenerationRequest(BaseModel):
    ai_model: str | None = Field(default=None, max_length=80)
    texture_model: str | None = Field(default=None, max_length=80)
    pose_mode: Literal["a-pose", "t-pose"] = "a-pose"
    multi_view: bool = True

class CharacterRetargetRequest(BaseModel):
    choreography: dict = Field(...)
    character_name: str | None = Field(default=None, max_length=120)


class CharacterRigRequest(BaseModel):
    height_meters: float = Field(default=1.7, ge=0.3, le=3.5)
    skeleton_template: Literal["meshyrig", "mixamo", "ue5_mannequin", "max_biped", "unity_humanoid", "maya_human_ik", "blender_rigify_basic_human", "cc5_hd_neutral_base", "daz_genesis9"] = "mixamo"
    include_fingers: bool = False


class ScriptFilmVerificationRequest(BaseModel):
    screenplay_text: str = Field(default="", max_length=40000)
    scene_requirements: list[dict] = Field(default_factory=list, max_length=20)
    include_audio_transcription: bool = True

class PlanIdentityReference(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    entity_type: str = Field(default="character", max_length=40)
    reference_image_url: str = Field(min_length=8, max_length=500)
    description: str = Field(default="", max_length=1200)
    visual_attributes: dict = Field(default_factory=dict)

class PlanIdentityReferenceBatch(BaseModel):
    references: list[PlanIdentityReference] = Field(min_length=1, max_length=12)

class PlanMusicAsset(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    id: str | None = Field(default=None, max_length=100)
    label: str = Field(default="Music", max_length=160)
    start: float = Field(default=0, ge=0, le=86400)
    duration: float = Field(default=60, gt=0, le=3600)
    volume: float = Field(default=35, ge=0, le=150)
    fade_in: float = Field(default=0, ge=0, le=30)
    fade_out: float = Field(default=0, ge=0, le=30)
    dialogue_ducking: bool = True

class PlanMusicAssetBatch(BaseModel):
    assets: list[PlanMusicAsset] = Field(min_length=1, max_length=40)

class ContinuityApproval(BaseModel):
    acknowledge_flags: bool = False
    note: str = Field(min_length=8, max_length=1000)

class RepairApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)
    acknowledge_flags: bool = False


class QualityReviewApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)

class DirectorReviewApproval(BaseModel):
    note: str = Field(min_length=8, max_length=1000)

class DirectorCutRequest(BaseModel):
    title: str = Field(default="Hifield Film", min_length=1, max_length=160)

class PlanAssemblyRequest(BaseModel):
    title: str = Field(default="Hifield Film", min_length=1, max_length=160)
    voice_assets: list[dict] = Field(default_factory=list, max_length=80)
    music_assets: list[dict] = Field(default_factory=list, max_length=40)
    width: Literal[1280, 1920] = 1920
    height: Literal[720, 1080] = 1080
    fps: Literal[24, 25, 30] = 24
    render: bool = True

class PipelineBuildRequest(BaseModel):
    title:str=Field(default="Hifield Film",max_length=160)
    shots:list[dict]=Field(min_length=1,max_length=80)
    voice_assets:list[dict]=Field(default_factory=list,max_length=80)
    music_assets:list[dict]=Field(default_factory=list,max_length=40)
    width:int=Field(default=1920,ge=640,le=3840)
    height:int=Field(default=1080,ge=360,le=2160)
    fps:int=Field(default=24,ge=12,le=60)


def record_usage_event(user_id, task, provider, model, units, unit_type, metadata=None, project_id=None, cost_usd=None):
    """Best-effort metering hook for generation adapters; does not fail generation."""
    try:
        estimated, _ = estimate_cost(provider, model, float(units), unit_type)
        cost = float(cost_usd) if cost_usd is not None else estimated
        credits = round(cost * 1000, 4) if cost else float(units)
        if _supabase_platform_data_enabled():
            from . import supabase_platform_store as store
            store.record_usage({
                "id": uuid.uuid4().hex, "user_id": user_id, "project_id": project_id,
                "task": task, "provider": provider, "model": model, "units": float(units),
                "unit_type": unit_type, "cost_usd": cost, "credits": credits,
                "created_at": time.time(), "metadata": metadata or {},
            })
        else:
            with db() as c:
                c.execute("INSERT INTO usage VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (uuid.uuid4().hex,user_id,project_id,task,provider,model,float(units),unit_type,cost,credits,time.time(),json.dumps(metadata or {})[:8000]))
    except Exception:
        return False
    return True

def _model_routes():
    try:return json.loads(os.getenv("HIFIELD_MODEL_ROUTES","{}"))
    except json.JSONDecodeError:return {}

def choose_route(task:str):
    entry=_model_routes().get(task) or _model_routes().get("default") or {}
    candidates=entry.get("candidates",[]) if isinstance(entry,dict) else []
    if not candidates:
        candidates=[{"provider":settings.provider,"model":settings.model}]
        candidates += [{"provider":"openai_compatible","model":m.strip()} for m in os.getenv("HIFIELD_MODEL_FALLBACKS","").split(",") if m.strip()]
    healthy=[x for x in candidates if isinstance(x,dict) and x.get("provider") and x.get("model")]
    if not healthy:raise HTTPException(503,"No model route configured for this task.")
    return {"task":task,"primary":healthy[0],"fallbacks":healthy[1:],"strategy":"ordered; retry only on retryable provider failures","configured_candidates":len(healthy)}

def estimate_cost(provider:str,model:str,units:float,unit_type:str):
    try:rates=json.loads(os.getenv("HIFIELD_MODEL_PRICING_USD","{}"))
    except json.JSONDecodeError:rates={}
    rate=float(rates.get(f"{provider}:{model}:{unit_type}",0))
    return round(rate*units,8),rate

@router.post("/auth/register",status_code=201)
def register(data:Register):
    if len(TOKEN_SECRET)<32: raise HTTPException(503,"Set HIFIELD_AUTH_SECRET before enabling account registration.")
    email=data.email.strip().lower()
    if "@" not in email or "." not in email.split("@")[-1]:raise HTTPException(422,"Enter a valid email address.")
    try:hashed=_hash_password(data.password)
    except ValueError as exc:raise HTTPException(422,str(exc))
    uid=uuid.uuid4().hex
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        try:
            store.create_user(uid, email, hashed, time.time(), "user")
        except Exception as exc:
            if "23505" in str(exc) or "duplicate" in str(exc).lower() or "unique" in str(exc).lower():
                raise HTTPException(409,"An account with this email already exists.")
            raise HTTPException(503,"Supabase account storage is unavailable.") from exc
    else:
        try:
            with db() as c:c.execute("INSERT INTO users VALUES(?,?,?,?,?)",(uid,email,hashed,time.time(),"user"))
        except sqlite3.IntegrityError:raise HTTPException(409,"An account with this email already exists.")
    refresh_token,family_id=_issue_refresh_token(uid)
    access_token=_token(uid,"user",family_id)
    return {"user":{"id":uid,"email":email,"role":"user"},"access_token":access_token,"refresh_token":refresh_token,"token_type":"bearer","expires_in":86400,"refresh_expires_in":30*86400}

@router.post("/auth/login")
def login(data:Login):
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        row = store.get_user_by_email(data.email.strip().lower())
    else:
        with db() as c:row=c.execute("SELECT * FROM users WHERE email=?",(data.email.strip().lower(),)).fetchone()
    if not row or not _verify_password(data.password,row["password_hash"]):raise HTTPException(401,"Email or password is incorrect.")
    refresh_token,family_id=_issue_refresh_token(row["id"])
    access_token=_token(row["id"],row["role"],family_id)
    return {"user":{"id":row["id"],"email":row["email"],"role":row["role"]},"access_token":access_token,"refresh_token":refresh_token,"token_type":"bearer","expires_in":86400,"refresh_expires_in":30*86400}

@router.post("/auth/refresh")
def refresh_access_token(data:RefreshRequest):
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        now = int(time.time())
        rotated_token = secrets.token_urlsafe(48)
        result = store.rotate_refresh_token(
            hashlib.sha256(data.refresh_token.encode()).hexdigest(),
            hashlib.sha256(rotated_token.encode()).hexdigest(),
            uuid.uuid4().hex, now,
        )
        if result.get("status") != "rotated":
            raise HTTPException(401,"Refresh token is invalid, expired, revoked or already used.")
        user = store.get_user_by_id(result["user_id"])
        if not user:
            raise HTTPException(401,"Account no longer exists.")
        access_token = _token(result["user_id"], user["role"], result["family_id"])
        return {"access_token":access_token,"refresh_token":rotated_token,"token_type":"bearer",
                "expires_in":86400,"refresh_expires_in":30*86400}
    token_hash=hashlib.sha256(data.refresh_token.encode()).hexdigest()
    now=int(time.time())
    invalid=False
    rotated_token=None
    family_id=None
    user_id=None
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        row=c.execute(
            "SELECT id,user_id,family_id,expires_at,used_at,revoked_at FROM auth_refresh_tokens WHERE token_hash=?",
            (token_hash,),
        ).fetchone()
        if not row:
            invalid=True
        elif row["revoked_at"] is not None or row["used_at"] is not None or row["expires_at"] < now:
            invalid=True
            if row["used_at"] is not None:
                c.execute("UPDATE auth_refresh_tokens SET revoked_at=? WHERE family_id=? AND revoked_at IS NULL",
                          (now,row["family_id"]))
                c.execute("UPDATE auth_sessions SET revoked_at=? WHERE family_id=? AND revoked_at IS NULL",
                          (now,row["family_id"]))
                c.execute(
                    "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
                    (uuid.uuid4().hex,row["user_id"],"refresh_token.replay_detected","auth_refresh_family",row["family_id"],now,"{}"),
                )
        else:
            user_id=row["user_id"]
            family_id=row["family_id"]
            rotated_token=secrets.token_urlsafe(48)
            new_id=uuid.uuid4().hex
            c.execute("UPDATE auth_refresh_tokens SET used_at=?,replaced_by_id=? WHERE id=? AND used_at IS NULL AND revoked_at IS NULL",
                      (now,new_id,row["id"]))
            c.execute(
                "INSERT INTO auth_refresh_tokens(id,user_id,family_id,token_hash,created_at,expires_at,used_at,revoked_at,replaced_by_id) VALUES(?,?,?,?,?,?,NULL,NULL,NULL)",
                (new_id,user_id,family_id,hashlib.sha256(rotated_token.encode()).hexdigest(),now,now+30*86400),
            )
            c.execute(
                "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
                (uuid.uuid4().hex,user_id,"refresh_token.rotated","auth_refresh_family",family_id,now,"{}"),
            )
    if invalid or not user_id or not family_id or not rotated_token:
        raise HTTPException(401,"Refresh token is invalid, expired, revoked or already used.")
    with db() as c:
        user=c.execute("SELECT role FROM users WHERE id=?",(user_id,)).fetchone()
    if not user:
        raise HTTPException(401,"Account no longer exists.")
    access_token=_token(user_id,user["role"],family_id)
    return {"access_token":access_token,"refresh_token":rotated_token,"token_type":"bearer",
            "expires_in":86400,"refresh_expires_in":30*86400}

@router.get("/auth/me")
def me(user=Depends(current_user)):
    return {key:value for key,value in user.items() if not key.startswith("_")}


@router.post("/auth/logout")
def logout(user=Depends(current_user)):
    now=time.time()
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        store.revoke_family(user["id"], user["_refresh_family_id"], now)
        return {"status":"logged_out"}
    with db() as c:
        c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at=? WHERE family_id=? AND user_id=? AND revoked_at IS NULL",
            (now,user["_refresh_family_id"],user["id"]),
        )
        c.execute(
            "UPDATE auth_sessions SET revoked_at=? WHERE family_id=? AND user_id=? AND revoked_at IS NULL",
            (now,user["_refresh_family_id"],user["id"]),
        )
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex,user["id"],"session.family_revoked","auth_refresh_family",user["_refresh_family_id"],now,"{}"),
        )
    return {"status":"logged_out"}

@router.post("/auth/sessions/revoke-all")
def revoke_all_sessions(user=Depends(current_user)):
    now=time.time()
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        store.revoke_all(user["id"], now)
        return {"status":"all_sessions_revoked","reauthentication_required":True}
    with db() as c:
        c.execute(
            "UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (now,user["id"]),
        )
        c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (now,user["id"]),
        )
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex,user["id"],"sessions.revoked_all","account",user["id"],now,"{}"),
        )
    return {"status":"all_sessions_revoked","reauthentication_required":True}


def revoke_all_sessions(user=Depends(current_user)):
    now=time.time()
    with db() as c:
        c.execute(
            "UPDATE auth_sessions SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (now,user["id"]),
        )
        c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at=? WHERE user_id=? AND revoked_at IS NULL",
            (now,user["id"]),
        )
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex,user["id"],"sessions.revoked_all","account",user["id"],now,"{}"),
        )
    return {"status":"all_sessions_revoked","reauthentication_required":True}


@router.get("/auth/sessions")
def list_auth_sessions(user=Depends(current_user)):
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        return {"sessions": store.list_sessions(user["id"], time.time(), user["_session_id"])}
    with db() as c:
        rows=c.execute(
            "SELECT id,created_at,expires_at FROM auth_sessions "
            "WHERE user_id=? AND revoked_at IS NULL AND expires_at>=? ORDER BY created_at DESC",
            (user["id"],time.time()),
        ).fetchall()
    return {"sessions":[{**dict(row),"current":row["id"]==user["_session_id"]} for row in rows]}


@router.get("/security/audit-events")
def list_security_audit_events(limit: int = 50, before: float | None = None,
                               user=Depends(current_user)):
    """Return only the caller's own security history; never expose other tenants' events."""
    page_size = max(1, min(int(limit), 100))
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        return store.list_audit_events(user["id"], page_size, before)
    with db() as c:
        if before is None:
            rows = c.execute(
                "SELECT id,action,resource_type,resource_id,created_at,metadata_json "
                "FROM security_audit_events WHERE actor_user_id=? "
                "ORDER BY created_at DESC,id DESC LIMIT ?",
                (user["id"], page_size),
            ).fetchall()
        else:
            rows = c.execute(
                "SELECT id,action,resource_type,resource_id,created_at,metadata_json "
                "FROM security_audit_events WHERE actor_user_id=? AND created_at<? "
                "ORDER BY created_at DESC,id DESC LIMIT ?",
                (user["id"], float(before), page_size),
            ).fetchall()
    events = []
    for row in rows:
        try:
            metadata = json.loads(row["metadata_json"] or "{}")
        except (TypeError, json.JSONDecodeError):
            metadata = {}
        events.append({
            "id": row["id"], "action": row["action"],
            "resource_type": row["resource_type"], "resource_id": row["resource_id"],
            "created_at": row["created_at"], "metadata": metadata,
        })
    return {"events": events, "limit": page_size,
            "next_before": events[-1]["created_at"] if len(events) == page_size else None}


@router.delete("/auth/sessions/{session_id}")
def revoke_auth_session(session_id: str,user=Depends(current_user)):
    now=time.time()
    if _supabase_auth_enabled():
        from . import supabase_auth_store as store
        if not store.revoke_session(user["id"], session_id, now):
            raise HTTPException(404,"Session not found.")
        return {"session_id":session_id,"status":"revoked"}
    with db() as c:
        row=c.execute(
            "SELECT family_id FROM auth_sessions WHERE id=? AND user_id=? AND revoked_at IS NULL",
            (session_id,user["id"]),
        ).fetchone()
        if not row:
            raise HTTPException(404,"Session not found.")
        c.execute(
            "UPDATE auth_refresh_tokens SET revoked_at=? WHERE family_id=? AND user_id=? AND revoked_at IS NULL",
            (now,row["family_id"],user["id"]),
        )
        c.execute(
            "UPDATE auth_sessions SET revoked_at=? WHERE family_id=? AND user_id=? AND revoked_at IS NULL",
            (now,row["family_id"],user["id"]),
        )
        c.execute(
            "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) VALUES(?,?,?,?,?,?,?)",
            (uuid.uuid4().hex,user["id"],"session.family_revoked","auth_refresh_family",row["family_id"],now,"{}"),
        )
    return {"session_id":session_id,"status":"revoked"}

@router.get("/providers/routes")
def provider_routes(user=Depends(current_user)):
    return {"routes":describe_routes(),"secrets_exposed":False,"routing_config_env":"HIFIELD_MODEL_ROUTES"}

@router.get("/providers/health")
def provider_health(user=Depends(current_user)):
    """Configuration readiness only; deliberately does not make billable vendor calls."""
    routes=describe_routes()
    readiness={
        "text":bool(settings.api_key and routes.get("text",{}).get("configured")),
        "image":bool(settings.api_key and routes.get("image",{}).get("configured")),
        "speech":bool(settings.api_key and routes.get("speech",{}).get("configured")),
        "video":bool(settings.video_api_key and routes.get("video",{}).get("configured")),
        "character_3d":bool(settings.meshy_api_key),
    }
    return {"status":"configuration_check","live_vendor_probe":False,"modalities":{
        task:{"configured":readiness.get(task,False),"route":routes.get(task,{})}
        for task in ("text","image","speech","video","character_3d")
    },"note":"This endpoint checks local configuration only; it does not validate credentials or contact providers."}

@router.get("/providers/catalog")
def provider_catalog(user=Depends(current_user)):
    routes=describe_routes()
    return {"configured":{"text":bool(settings.api_key and routes.get("text",{}).get("configured")),"image":bool(settings.api_key and routes.get("image",{}).get("configured")),"video":bool(settings.video_api_key and describe_routes().get("video",{}).get("configured")),"speech":bool(settings.api_key and settings.audio_model),"character_3d":bool(settings.meshy_api_key)},"routing_config_env":"HIFIELD_MODEL_ROUTES","fallback_config_env":"HIFIELD_MODEL_FALLBACKS","pricing_config_env":"HIFIELD_MODEL_PRICING_USD","note":"Provider credentials are never returned. Existing image/video/audio adapters still require provider-specific request mapping."}

@router.post("/usage")
def record_usage(data:UsageRecord,user=Depends(current_user)):
    estimated,rate=estimate_cost(data.provider,data.model,data.units,data.unit_type)
    cost=data.cost_usd if data.cost_usd is not None else estimated
    credits=round(cost*1000,4) if cost else data.units
    uid=uuid.uuid4().hex
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        store.record_usage({"id":uid,"user_id":user["id"],"project_id":data.project_id,
            "task":data.task,"provider":data.provider,"model":data.model,"units":data.units,
            "unit_type":data.unit_type,"cost_usd":cost,"credits":credits,
            "created_at":time.time(),"metadata":data.metadata})
    else:
        with db() as c:c.execute("INSERT INTO usage VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",(uid,user["id"],data.project_id,data.task,data.provider,data.model,data.units,data.unit_type,cost,credits,time.time(),json.dumps(data.metadata)[:8000]))
    return {"id":uid,"cost_usd":cost,"credits":credits,"estimated":data.cost_usd is None and rate>0,"rate_per_unit":rate}

@router.get("/usage")
def usage_summary(user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        return store.usage_summary(user["id"])
    with db() as c:
        rows=c.execute("SELECT task,provider,model,unit_type,SUM(units) units,SUM(cost_usd) cost_usd,SUM(credits) credits,COUNT(*) events FROM usage WHERE user_id=? GROUP BY task,provider,model,unit_type ORDER BY cost_usd DESC",(user["id"],)).fetchall()
        total=c.execute("SELECT COALESCE(SUM(cost_usd),0) cost,COALESCE(SUM(credits),0) credits,COUNT(*) events FROM usage WHERE user_id=?",(user["id"],)).fetchone()
    return {"totals":dict(total),"by_model":[dict(r) for r in rows],"currency":"USD","note":"Costs are estimates unless provider-reported cost is supplied; credits are internal metering units, not provider credits."}

@router.post("/jobs",status_code=202)
def enqueue_job(data:JobCreate,user=Depends(current_user)):
    jid=uuid.uuid4().hex;now=time.time()
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        store.enqueue_job(jid,user["id"],data.kind,data.payload,now)
        return {"job_id":jid,"status":"queued","queue":"supabase-postgres","message":"A worker can claim this job using the authenticated worker endpoint."}
    with db() as c:c.execute("INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",(jid,user["id"],data.kind,json.dumps(data.payload),"queued",now,now))
    return {"job_id":jid,"status":"queued","queue":"sqlite-persistent","message":"A worker can claim this job using the worker endpoint."}

@router.get("/jobs/{job_id}")
def job_status(job_id:str,user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        row=store.get_job(job_id,user["id"])
        if not row:raise HTTPException(404,"Job not found.")
        return row
    with db() as c:row=c.execute("SELECT * FROM jobs WHERE id=? AND user_id=?",(job_id,user["id"])).fetchone()
    if not row:raise HTTPException(404,"Job not found.")
    out=dict(row);out.pop("lease_token",None)
    out["payload"]=json.loads(out["payload"]);out["result"]=json.loads(out["result"]) if out["result"] else None
    return out

@router.get("/workers/queue")
def worker_queue_status(user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        rows=store.queue_summary(user["id"])
    else:
        with db() as c:
            rows = c.execute(
                "SELECT kind,status,COUNT(*) AS count FROM jobs WHERE user_id=? GROUP BY kind,status ORDER BY kind,status",
                (user["id"],),
            ).fetchall()
        rows=[dict(row) for row in rows]
    return {"jobs": rows, "worker_kind": "orchestrator_shot", "note": "Queue counts are scoped to the authenticated account. Shot jobs are executed by the dedicated local Hifield worker."}

def _require_worker_secret(supplied: str | None) -> None:
    if not WORKER_SECRET or not hmac.compare_digest(supplied or "", WORKER_SECRET):
        raise HTTPException(403, "Worker authentication failed.")


@router.post("/workers/queue-dispatch", status_code=202)
def dispatch_queue_wakeup(data: JobWakeup,
                          authorization: str | None = Header(default=None),
                          idempotency_key: str | None = Header(default=None)):
    """Validate a Cloudflare wakeup against the already-persisted, owner-scoped job.

    The queue message is only a notification; the canonical job payload and state
    remain in Hifield's durable platform queue. Repeated deliveries are harmless.
    """
    supplied = (authorization or "").removeprefix("Bearer ")
    _require_worker_secret(supplied)
    import re
    uuid_pattern = re.compile(r"^(?:[0-9a-f]{32}|[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12})$", re.I)
    if not all(uuid_pattern.fullmatch(value) for value in (data.job_id, data.owner_id, data.project_id)):
        raise HTTPException(422, "Queue wakeup identifiers must be UUIDs.")
    if idempotency_key and idempotency_key != data.job_id:
        raise HTTPException(400, "Idempotency key must match the job ID.")
    try:
        from datetime import datetime
        datetime.fromisoformat(data.created_at.replace("Z", "+00:00"))
    except (TypeError, ValueError):
        raise HTTPException(422, "Queue wakeup timestamp is invalid.")
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        job = store.get_job(data.job_id, data.owner_id)
    else:
        with db() as c:
            row = c.execute(
                "SELECT id,user_id,kind,payload,status FROM jobs WHERE id=? AND user_id=?",
                (data.job_id, data.owner_id),
            ).fetchone()
        job = dict(row) if row else None
        if job:
            job["payload"] = json.loads(job["payload"])
    if not job:
        raise HTTPException(404, "Queued job not found for this owner.")
    if job.get("kind") not in {"orchestrator_shot", "orchestrator_repair"}:
        raise HTTPException(422, "Queue wakeup does not target a supported production job.")
    payload = job.get("payload") or {}
    if str(payload.get("project_id") or "") != data.project_id:
        raise HTTPException(404, "Queued job not found for this project.")
    return {"accepted": True, "job_id": data.job_id, "status": job.get("status"),
            "dispatch": "validated_against_durable_queue", "idempotent": True}


@router.post("/workers/claim")
def claim_job(x_hifield_worker_secret: str | None = Header(default=None)):
    _require_worker_secret(x_hifield_worker_secret)
    now = time.time()
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        return {"job": store.claim_job(now, 300)}
    with db() as c:
        c.execute("BEGIN IMMEDIATE")
        # Only reclaim jobs handled by this API worker; never reset the local
        # orchestrator-shot worker's leases.
        c.execute(
            "UPDATE jobs SET status='queued', lease_until=NULL, lease_token=NULL, updated_at=? "
            "WHERE status='running' AND lease_until IS NOT NULL AND lease_until<? "
            "AND kind NOT IN ('orchestrator_shot','orchestrator_repair')",
            (now, now),
        )
        row = c.execute(
            "SELECT * FROM jobs WHERE status='queued' AND kind NOT IN ('orchestrator_shot','orchestrator_repair') "
            "ORDER BY created_at LIMIT 1"
        ).fetchone()
        if row is None:
            return {"job": None}
        lease_token = secrets.token_urlsafe(32)
        lease_until = now + 300
        cur = c.execute(
            "UPDATE jobs SET status='running', attempts=attempts+1, lease_until=?, "
            "lease_token=?, updated_at=? WHERE id=? AND status='queued' AND kind NOT IN ('orchestrator_shot','orchestrator_repair')",
            (lease_until, lease_token, now, row["id"]),
        )
        if not cur.rowcount:
            return {"job": None}
        return {"job": {
            "id": row["id"], "user_id": row["user_id"], "kind": row["kind"],
            "payload": json.loads(row["payload"]), "lease_until": lease_until,
            "lease_token": lease_token,
        }}


@router.post("/workers/{job_id}/complete")
def complete_job(job_id: str, data: JobComplete,
                 x_hifield_worker_secret: str | None = Header(default=None)):
    _require_worker_secret(x_hifield_worker_secret)
    now = time.time()
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        if not store.complete_job(job_id, data.lease_token, now, data.result):
            raise HTTPException(409, "Job lease is invalid, expired, or no longer active.")
        return {"job_id": job_id, "status": "succeeded"}
    with db() as c:
        cur = c.execute(
            "UPDATE jobs SET status='succeeded', result=?, lease_until=NULL, lease_token=NULL, "
            "updated_at=? WHERE id=? AND status='running' AND lease_token=? AND lease_until>=? "
            "AND kind NOT IN ('orchestrator_shot','orchestrator_repair')",
            (json.dumps(data.result)[:50000], now, job_id, data.lease_token, now),
        )
        if not cur.rowcount:
            raise HTTPException(409, "Job lease is invalid, expired, or no longer active.")
    return {"job_id": job_id, "status": "succeeded"}


@router.post("/workers/{job_id}/fail")
def fail_job(job_id: str, data: JobFailure,
             x_hifield_worker_secret: str | None = Header(default=None)):
    _require_worker_secret(x_hifield_worker_secret)
    now = time.time()
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        status = store.fail_job(job_id, data.lease_token, now, data.error, data.retry)
        if status is None:
            raise HTTPException(409, "Job lease is invalid, expired, or no longer active.")
        return {"job_id": job_id, "status": status}
    with db() as c:
        row = c.execute(
            "SELECT attempts FROM jobs WHERE id=? AND status='running' AND lease_token=? "
            "AND lease_until>=? AND kind NOT IN ('orchestrator_shot','orchestrator_repair')",
            (job_id, data.lease_token, now),
        ).fetchone()
        if row is None:
            raise HTTPException(409, "Job lease is invalid, expired, or no longer active.")
        retry = data.retry and int(row["attempts"]) < 3
        cur = c.execute(
            "UPDATE jobs SET status=?, error=?, lease_until=NULL, lease_token=NULL, updated_at=? "
            "WHERE id=? AND status='running' AND lease_token=? AND lease_until>=?",
            ("queued" if retry else "failed", data.error, now, job_id, data.lease_token, now),
        )
        if not cur.rowcount:
            raise HTTPException(409, "Job lease is invalid, expired, or no longer active.")
    return {"job_id": job_id, "status": "queued" if retry else "failed"}

@router.post("/pipeline/scenes/to-shots")
def scene_to_shots(data:SceneShotRequest,user=Depends(current_user)):
    paragraphs=[p.strip() for p in data.scene_text.splitlines() if p.strip()] or [data.scene_text.strip()]
    shots=[]
    for i in range(data.shot_count):
        source=paragraphs[min(len(paragraphs)-1,int(i*len(paragraphs)/data.shot_count))]
        kind=["wide establishing","medium two-shot","over-the-shoulder","close-up","reaction shot"][i%5]
        shots.append({"shot_id":f"{data.scene_id}-SH{i+1:02d}","scene_id":data.scene_id,"order":i+1,"shot_type":kind,"visual_description":source,"camera":{"movement":"static" if i%3==0 else "slow push-in","lens_mm":[24,35,50,85,50][i%5]},"lighting":"motivated cinematic lighting","performance":"preserve character intent and continuity","duration_seconds":4 if i else 6,"fps":data.fps,"visual_style":data.visual_style,"generation_prompt":f"{data.visual_style}; {kind}; {source}; maintain cast, costume, geography and screen direction."})
    return {"format":"HIFIELD_SHOT_PLAN_V1","scene_id":data.scene_id,"shots":shots,"note":"Structured shot-list draft. It does not itself generate footage."}


@router.post("/pipeline/orchestrate", status_code=202)
def orchestrate_production(data: OrchestratorRequest, user=Depends(current_user)):
    """Build a canon-aware creative plan and queue one future generation request per shot."""
    if data.project_id:
        from .projects import project_owned_by
        if not project_owned_by(data.project_id, user["id"]):
            raise HTTPException(404, "Project not found for this account.")
    source = data.model_dump()
    try:
        plan = build_orchestration_plan(source)
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    except Exception as exc:
        raise HTTPException(502, "The production planner could not complete this request.") from exc
    video_routes = describe_routes().get("video", {})
    video_route = {
        "configured": bool(video_routes.get("configured")),
        "primary": video_routes.get("primary"),
        "fallbacks": video_routes.get("fallbacks", []),
        "selection": "configured_priority_order",
        "selection_note": "Uses the first configured Replicate route; automatic quality/latency/cost scoring is not yet available."
    } if video_routes.get("configured") else {"configured": False, "selection": "not_configured"}
    shot_jobs = build_shot_job_payloads(plan, data.project_id, uuid.uuid4().hex, video_route)
    if not shot_jobs:
        raise HTTPException(502, "The production planner returned no usable shots.")
    if len(shot_jobs) > 80:
        raise HTTPException(422, "The plan exceeds the 80-shot queue limit. Reduce scene complexity.")
    plan_id = shot_jobs[0]["payload"]["plan_id"]
    now = time.time()
    queued = []
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        for item in shot_jobs:
            job_id = uuid.uuid4().hex
            store.enqueue_job(job_id, user["id"], item["kind"], item["payload"], now)
            queued.append({"job_id": job_id, "shot_id": item["payload"]["shot"]["shot_id"], "status": "queued"})
    else:
        with db() as c:
            for item in shot_jobs:
                job_id = uuid.uuid4().hex
                c.execute(
                    "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                    (job_id, user["id"], item["kind"], json.dumps(item["payload"]), "queued", now, now)
                )
                queued.append({"job_id": job_id, "shot_id": item["payload"]["shot"]["shot_id"], "status": "queued"})
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "production_plan", plan_id, {
        "title": data.title,
        "project_id": data.project_id,
        "brief": data.brief,
        "visual_style": data.visual_style,
        "target_runtime_seconds": data.target_runtime_seconds,
        "character_bible": data.character_bible,
        "world_bible": data.world_bible,
        "plan": plan,
        "queue": queued,
        "execution_state": "queued_not_generated",
        "video_route": video_route,
        }, "queued", now)
    return {
        "plan_id": plan_id,
        "project_id": data.project_id,
        "plan": plan,
        "queue": queued,
        "execution_state": "queued_not_generated",
        "video_route": video_route,
        "note": "This creates a creative production plan and persistent per-shot requests. A worker must implement the video_generation_request action; no video, voice or music assets are generated by this endpoint."
    }

@router.post("/pipeline/assemble")
def assemble_pipeline(data:PipelineBuildRequest,user=Depends(current_user)):
    clips=[];cursor=0.0
    for i,shot in enumerate(data.shots):
        url=shot.get("video_url") or shot.get("url")
        if not isinstance(url,str) or not account_media_url_owned(url,user["id"]):raise HTTPException(404,f"Shot {i+1} media is not available to this account.")
        duration=max(.1,min(float(shot.get("duration_seconds",shot.get("duration",5))),1800))
        clips.append({"id":str(shot.get("shot_id",f"shot-{i+1}")),"order":i,"label":str(shot.get("label",f"Shot {i+1}")),"kind":"video","url":url,"track":"V1","start":cursor,"duration":duration,"trimIn":0,"trimOut":0,"volume":0,"subtitle":str(shot.get("subtitle","")),"transition":shot.get("transition","cut")})
        cursor+=duration
    for assets in (data.voice_assets,data.music_assets):
        for asset in assets:
            url=asset.get("url")
            if not isinstance(url,str) or not account_media_url_owned(url,user["id"]):raise HTTPException(404,"Audio media is not available to this account.")
            clips.append({"id":str(asset.get("id",uuid.uuid4().hex)),"order":len(clips),"label":str(asset.get("label","Audio")),"kind":"voice","url":url,"track":"A1","start":max(0,float(asset.get("start",0))),"duration":max(.1,min(float(asset.get("duration",cursor)),3600)),"trimIn":0,"trimOut":0,"volume":float(asset.get("volume",100)),"fadeIn":float(asset.get("fade_in",0)),"fadeOut":float(asset.get("fade_out",0))})
    return {"format":"HIFIELD_EDL_V1","title":data.title,"width":data.width,"height":data.height,"fps":data.fps,"clips":clips,"duration_seconds":cursor,"tracks":{"video":1,"audio":len(data.voice_assets)+len(data.music_assets)},"render_endpoint":"/api/v1/render","sync":"voice/music time-aligned on A1 and mixed by FFmpeg renderer"}

def upload_signature_matches(content_type: str, prefix: bytes) -> bool:
    """Reject content whose leading bytes do not match its declared media type."""
    if not isinstance(prefix, bytes) or not prefix:
        return False
    signatures = {
        "image/png": lambda b: b.startswith(b"\x89PNG\r\n\x1a\n"),
        "image/jpeg": lambda b: b.startswith(b"\xff\xd8\xff"),
        "image/webp": lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WEBP",
        "audio/wav": lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WAVE",
        "audio/x-wav": lambda b: len(b) >= 12 and b[:4] == b"RIFF" and b[8:12] == b"WAVE",
        "audio/mpeg": lambda b: b.startswith(b"ID3") or (len(b) >= 2 and b[0] == 0xFF and (b[1] & 0xE0) == 0xE0),
        "audio/mp4": lambda b: len(b) >= 8 and b[4:8] == b"ftyp",
        "audio/ogg": lambda b: b.startswith(b"OggS"),
        "video/mp4": lambda b: len(b) >= 8 and b[4:8] == b"ftyp",
        "video/webm": lambda b: b.startswith(b"\x1a\x45\xdf\xa3"),
        "model/gltf-binary": lambda b: b.startswith(b"glTF"),
        "application/json": lambda b: b.lstrip().startswith((b"{", b"[")),
    }
    validator = signatures.get(content_type.lower())
    return bool(validator and validator(prefix))


@router.post("/storage/upload-intent")
def storage_upload_intent(data:dict,user=Depends(current_user)):
    """Issue a short-lived, account-scoped upload URL with a signed size/type contract."""
    name=str(data.get("filename","asset.bin"))
    if (len(name)>128 or name in (".","..") or
        not __import__("re").fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}",name)):
        raise HTTPException(422,"Filename must use only letters, numbers, dot, underscore or hyphen.")
    content_type=str(data.get("content_type","application/octet-stream")).lower()
    allowed_types={
        "application/octet-stream","application/json","model/gltf-binary",
        "image/jpeg","image/png","image/webp",
        "audio/mpeg","audio/mp4","audio/wav","audio/x-wav","audio/ogg",
        "video/mp4","video/webm",
    }
    if content_type not in allowed_types:
        raise HTTPException(422,"Unsupported upload content type.")
    size_bytes=data.get("size_bytes")
    if isinstance(size_bytes,bool) or not isinstance(size_bytes,int) or not 1<=size_bytes<=50*1024*1024:
        raise HTTPException(422,"size_bytes must be an integer between 1 and 52428800.")
    if os.getenv("HIFIELD_USER_UPLOADS_ENABLED", "false").strip().lower() != "true":
        raise HTTPException(503, "User uploads are disabled until durable cloud metadata and scanning are configured.")
    if _supabase_platform_data_enabled():
        raise HTTPException(503, "Legacy S3 uploads use SQLite metadata and are disabled in Supabase cloud mode.")
    bucket=os.getenv("HIFIELD_S3_BUCKET","")
    if not bucket:raise HTTPException(503,"Cloud storage is not configured. Set HIFIELD_S3_BUCKET and AWS credentials.")
    try:
        import boto3
        client=boto3.client("s3",region_name=os.getenv("AWS_REGION"))
        key=f"users/{user['id']}/{uuid.uuid4().hex}/{name}"
        params={"Bucket":bucket,"Key":key,"ContentType":content_type,
                "ContentLength":size_bytes,"ServerSideEncryption":"AES256"}
        url=client.generate_presigned_url("put_object",Params=params,ExpiresIn=600)
        asset_id=uuid.uuid4().hex
        with db() as c:
            c.execute(
                "INSERT INTO storage_assets(id,user_id,object_key,filename,content_type,size_bytes,status,created_at,uploaded_at) "
                "VALUES(?,?,?,?,?,?,?, ?,NULL)",
                (asset_id,user["id"],key,name,content_type,size_bytes,"pending_upload",time.time()),
            )
        _audit_event(user["id"],"storage.upload_intent_created","asset",asset_id,
                     {"size_bytes":size_bytes,"content_type":content_type})
        return {"asset_id":asset_id,"upload_url":url,"object_key":key,"method":"PUT","expires_in":600,
                "size_bytes":size_bytes,"content_type":content_type,"storage":"s3"}
    except ImportError:raise HTTPException(503,"Install boto3 to enable S3 storage.")
    except Exception:raise HTTPException(502,"Could not create a cloud storage upload URL.")

@router.post("/storage/complete")
def complete_storage_upload(data:StorageUploadComplete,user=Depends(current_user)):
    if os.getenv("HIFIELD_USER_UPLOADS_ENABLED", "false").strip().lower() != "true" or _supabase_platform_data_enabled():
        raise HTTPException(503, "Legacy S3 uploads are disabled until durable cloud metadata and scanning are configured.")
    with db() as c:
        row=c.execute(
            "SELECT object_key,content_type,size_bytes,status FROM storage_assets WHERE id=? AND user_id=?",
            (data.asset_id,user["id"]),
        ).fetchone()
    if not row:
        raise HTTPException(404,"Upload asset not found.")
    if row["status"] == "pending_scan":
        return {"asset_id":data.asset_id,"status":"pending_scan","available":False}
    if row["status"] != "pending_upload":
        raise HTTPException(409,"Upload is not awaiting completion.")
    try:
        import boto3
        client=boto3.client("s3",region_name=os.getenv("AWS_REGION"))
        head=client.head_object(Bucket=os.getenv("HIFIELD_S3_BUCKET",""),Key=row["object_key"])
        sample=client.get_object(
            Bucket=os.getenv("HIFIELD_S3_BUCKET",""),Key=row["object_key"],Range="bytes=0-4095"
        )
        prefix=sample["Body"].read(4096)
    except ImportError:
        raise HTTPException(503,"Install boto3 to enable S3 storage.")
    except Exception:
        raise HTTPException(409,"Uploaded object is not available for verification.")
    valid = (
        int(head.get("ContentLength",-1)) == int(row["size_bytes"]) and
        str(head.get("ContentType","")).lower() == str(row["content_type"]).lower() and
        head.get("ServerSideEncryption") == "AES256" and
        upload_signature_matches(str(row["content_type"]),prefix)
    )
    now=time.time()
    with db() as c:
        c.execute(
            "UPDATE storage_assets SET status=?,uploaded_at=? WHERE id=? AND user_id=? AND status='pending_upload'",
            ("pending_scan" if valid else "rejected",now,data.asset_id,user["id"]),
        )
    _audit_event(user["id"],"storage.upload_verified" if valid else "storage.upload_rejected",
                 "asset",data.asset_id,{"size_bytes":int(row["size_bytes"])})
    if not valid:
        raise HTTPException(422,"Uploaded object does not match the signed size, type and encryption contract.")
    return {"asset_id":data.asset_id,"status":"pending_scan","available":False,
            "note":"The asset remains unavailable until malware scanning and file-signature validation approve it."}


@router.get("/storage/assets")
def list_storage_assets(user=Depends(current_user)):
    if os.getenv("HIFIELD_USER_UPLOADS_ENABLED", "false").strip().lower() != "true" or _supabase_platform_data_enabled():
        raise HTTPException(503, "Legacy S3 uploads are disabled until durable cloud metadata and scanning are configured.")
    with db() as c:
        rows=c.execute(
            "SELECT id,filename,content_type,size_bytes,status,created_at,uploaded_at "
            "FROM storage_assets WHERE user_id=? ORDER BY created_at DESC LIMIT 200",
            (user["id"],),
        ).fetchall()
    return {"assets":[dict(row) for row in rows]}

def cleanup_abandoned_storage_assets(user: dict, now: float | None = None) -> dict:
    """Delete only this account's expired, never-activated uploads from private object storage."""
    current = float(time.time() if now is None else now)
    policies = {
        "pending_upload": 24 * 60 * 60,
        "rejected": 7 * 24 * 60 * 60,
        "pending_scan": 14 * 24 * 60 * 60,
        "quarantined": 30 * 24 * 60 * 60,
        "deleting": 60 * 60,
    }
    bucket = os.getenv("HIFIELD_S3_BUCKET", "").strip()
    if not bucket:
        raise HTTPException(503, "Cloud storage is not configured.")
    try:
        import boto3
        client = boto3.client("s3", region_name=os.getenv("AWS_REGION"))
    except ImportError as exc:
        raise HTTPException(503, "Install boto3 to enable cloud storage cleanup.") from exc
    deleted = []
    failed = 0
    for status, age_seconds in policies.items():
        cutoff = current - age_seconds
        with db() as conn:
            if status == "deleting":
                rows = conn.execute(
                    "SELECT id,object_key,created_at,cleanup_previous_status FROM storage_assets "
                    "WHERE user_id=? AND status='deleting' AND COALESCE(uploaded_at,created_at)<=? ORDER BY COALESCE(uploaded_at,created_at) LIMIT 500",
                    (user["id"], cutoff),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id,object_key,created_at,cleanup_previous_status FROM storage_assets "
                    "WHERE user_id=? AND status=? AND created_at<=? ORDER BY created_at LIMIT 500",
                    (user["id"], status, cutoff),
                ).fetchall()
        for row in rows:
            previous_status = row["cleanup_previous_status"] if status == "deleting" else status
            if status != "deleting":
                # Claim the row before touching S3 so a concurrent completion/scan
                # cannot race cleanup and lose a valid object.
                with db() as conn:
                    claimed = conn.execute(
                        "UPDATE storage_assets SET status='deleting',cleanup_previous_status=?,uploaded_at=? "
                        "WHERE id=? AND user_id=? AND status=? AND created_at=?",
                        (status, current, row["id"], user["id"], status, row["created_at"]),
                    )
                if not claimed.rowcount:
                    continue
            try:
                client.delete_object(Bucket=bucket, Key=row["object_key"])
                with db() as conn:
                    conn.execute(
                        "DELETE FROM storage_assets WHERE id=? AND user_id=? AND status='deleting'",
                        (row["id"], user["id"]),
                    )
                deleted.append(row["id"])
                _audit_event(user["id"], "storage.abandoned_asset_deleted", "asset", row["id"],
                             {"previous_status": previous_status})
            except Exception:
                with db() as conn:
                    conn.execute(
                        "UPDATE storage_assets SET status=?,cleanup_previous_status=NULL "
                        "WHERE id=? AND user_id=? AND status='deleting'",
                        (previous_status or "pending_upload", row["id"], user["id"]),
                    )
                failed += 1
    return {
        "deleted_count": len(deleted),
        "failed_count": failed,
        "deleted_asset_ids": deleted,
        "retention_seconds": policies,
        "protected_states": ["available"],
        "note": "Only expired unactivated or quarantined objects owned by the caller are eligible. Available assets are never removed by this routine.",
    }


@router.post("/storage/cleanup")
def cleanup_storage_assets(user=Depends(current_user)):
    return cleanup_abandoned_storage_assets(user)

def _scan_storage_asset(asset: dict) -> str:
    """Ask a configured trusted scanner to inspect a private S3 object; fail closed."""
    endpoint = os.getenv("HIFIELD_MALWARE_SCAN_URL", "").strip()
    token = os.getenv("HIFIELD_MALWARE_SCAN_TOKEN", "").strip()
    if not endpoint or not token:
        raise HTTPException(503, "Malware scanner is not configured; uploads remain unavailable.")
    parsed = urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password:
        raise HTTPException(503, "Malware scanner endpoint must be a trusted HTTPS URL.")
    import urllib.request
    payload = json.dumps({
        "asset_id": asset["id"], "bucket": os.getenv("HIFIELD_S3_BUCKET", ""),
        "object_key": asset["object_key"], "content_type": asset["content_type"],
        "size_bytes": int(asset["size_bytes"]),
    }).encode("utf-8")
    request = urllib.request.Request(
        endpoint, data=payload, method="POST",
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            verdict = json.loads(response.read(16384).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(503, "Malware scanner unavailable; asset remains quarantined from use.") from exc
    result = str(verdict.get("verdict", "")).lower()
    if result not in {"clean", "infected"}:
        raise HTTPException(503, "Malware scanner returned no authoritative verdict.")
    # A clean malware verdict alone is insufficient: require parser validation
    # and a digest from the trusted scanner before activation.
    digest = str(verdict.get("scanned_sha256", "")).lower()
    parser = str(verdict.get("parser", "")).strip()
    if result == "clean" and (
        verdict.get("format_valid") is not True or not parser or
        len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest)
    ):
        raise HTTPException(503, "Scanner did not provide required parser and SHA-256 validation.")
    return result


def scan_pending_storage_assets(limit: int = 50) -> dict:
    """Scan pending objects. No asset becomes available without an explicit clean verdict."""
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
        raise HTTPException(422, "limit must be between 1 and 200.")
    with db() as conn:
        rows = conn.execute(
            "SELECT id,user_id,object_key,content_type,size_bytes FROM storage_assets "
            "WHERE status='pending_scan' ORDER BY uploaded_at LIMIT ?", (limit,),
        ).fetchall()
    clean = infected = failed = 0
    for row in rows:
        asset = dict(row)
        try:
            verdict = _scan_storage_asset(asset)
            next_status = "available" if verdict == "clean" else "quarantined"
            with db() as conn:
                updated = conn.execute(
                    "UPDATE storage_assets SET status=? WHERE id=? AND user_id=? AND status='pending_scan'",
                    (next_status, asset["id"], asset["user_id"]),
                )
            if updated.rowcount:
                _audit_event(asset["user_id"], "storage.scan_" + verdict, "asset", asset["id"],
                             {"scanner_verdict": verdict})
                if verdict == "clean": clean += 1
                else: infected += 1
        except HTTPException:
            failed += 1
    return {"scanned": clean + infected, "clean": clean, "quarantined": infected,
            "failed_or_unavailable": failed, "note": "Only explicit clean scanner verdicts activate assets."}


@router.post("/workers/storage/maintain")
def maintain_storage_assets(limit: int = 50,
                            x_hifield_worker_secret: str | None = Header(default=None)):
    _require_worker_secret(x_hifield_worker_secret)
    scan = scan_pending_storage_assets(limit)
    with db() as conn:
        owners = [row["user_id"] for row in conn.execute(
            "SELECT DISTINCT user_id FROM storage_assets WHERE status IN ('pending_upload','rejected')"
        ).fetchall()]
    cleanup = {"deleted_count": 0, "failed_count": 0}
    for owner_id in owners:
        result = cleanup_abandoned_storage_assets({"id": owner_id})
        cleanup["deleted_count"] += result["deleted_count"]
        cleanup["failed_count"] += result["failed_count"]
    return {"scan": scan, "cleanup": cleanup}


@router.get("/research/model-development")
def model_development_roadmap(user=Depends(current_user)):
    return {"stage":"research_planning","phases":[{"name":"data governance","deliverables":["licensed dataset inventory","consent/provenance manifest","PII and rights screening"]},{"name":"baseline evaluation","deliverables":["task-specific benchmark","provider baseline","quality and latency metrics"]},{"name":"adaptation","deliverables":["task-specific fine-tunes or LoRA experiments","versioned training configs","held-out evaluation"]},{"name":"foundation research","deliverables":["compute and GPU budget","data scale study","safety and copyright review","reproducibility plan"]}],"status":"No proprietary foundation model has been trained by this repository. Foundation training is a separate research and compute programme."}

def _account_plan_jobs(plan_id: str, user_id: str):
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        records = store.list_jobs(user_id, "orchestrator_shot")
        jobs = []
        for record in records:
            row = dict(record)
            payload = row.get("payload") or {}
            result = row.get("result")
            if isinstance(payload, str):
                try: payload = json.loads(payload)
                except (TypeError, json.JSONDecodeError): continue
            if isinstance(result, str):
                try: result = json.loads(result) if result else None
                except (TypeError, json.JSONDecodeError): result = None
            row["payload"], row["result"] = payload, result
            if payload.get("plan_id") == plan_id:
                jobs.append(row)
        return jobs
    with db() as c:
        records = c.execute(
            "SELECT id,kind,payload,status,result,error,created_at,updated_at FROM jobs WHERE user_id=? AND kind='orchestrator_shot' ORDER BY created_at",
            (user_id,),
        ).fetchall()
    jobs = []
    for record in records:
        row = dict(record)
        try:
            row["payload"] = json.loads(row["payload"] or "{}")
            row["result"] = json.loads(row["result"]) if row["result"] else None
        except (TypeError, json.JSONDecodeError):
            continue
        if row["payload"].get("plan_id") == plan_id:
            jobs.append(row)
    return jobs

@router.get("/pipeline/plans/{plan_id}/readiness")
def production_plan_readiness(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    report = inspect_plan_jobs(plan_id, jobs)
    report["job_details"] = [
        {"job_id": row["id"], "shot_id": (row["payload"].get("shot") or {}).get("shot_id"),
         "status": row["status"], "error": row.get("error"),
         "video_url": (row.get("result") or {}).get("video_url")}
        for row in jobs
    ]
    with db() as c:
        audio_rows = c.execute("SELECT COUNT(*) AS n FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue'", (user["id"], plan_id)).fetchone()
    report["dialogue_assets"] = int(audio_rows["n"])
    with db() as c:
        music_rows = c.execute("SELECT SUM(CASE WHEN kind='music' THEN 1 ELSE 0 END) AS music, SUM(CASE WHEN kind='sfx' THEN 1 ELSE 0 END) AS sfx FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind IN ('music','sfx')", (user["id"], plan_id)).fetchone()
        reference_rows = c.execute("SELECT COUNT(*) AS n FROM plan_identity_refs WHERE user_id=? AND plan_id=?", (user["id"], plan_id)).fetchone()
        review = c.execute("SELECT status FROM plan_continuity_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"], plan_id)).fetchone()
        quality = c.execute("SELECT status FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"], plan_id)).fetchone()
        director = c.execute("SELECT status FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"], plan_id)).fetchone()
    report["music_assets"] = int(music_rows["music"] or 0)
    report["sfx_assets"] = int(music_rows["sfx"] or 0)
    report["identity_references"] = int(reference_rows["n"])
    report["continuity_review"] = review["status"] if review else "not_run"
    report["quality_review"] = quality["status"] if quality else "not_run"
    report["director_review"] = director["status"] if director else "not_run"
    with db() as c:
        sync_review = c.execute("SELECT status,source_manifest FROM plan_audio_visual_sync WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],plan_id)).fetchone()
    report["audio_visual_sync_review"] = sync_review["status"] if sync_review else "not_run"
    if sync_review:
        _, current_sync_manifest = _build_account_audio_visual_sync(plan_id,user["id"],0.12)
        if current_sync_manifest != sync_review["source_manifest"]:
            report["audio_visual_sync_review"] = "stale"
    if not report["ready"]:
        report["next_action"] = "wait_for_shots"
    elif not report["identity_references"]:
        report["next_action"] = "add_identity_references"
    elif report["continuity_review"] != "approved":
        report["next_action"] = "run_and_approve_continuity"
    elif report["quality_review"] != "approved":
        report["next_action"] = "run_and_approve_visual_quality"
    elif report["director_review"] != "approved":
        report["next_action"] = "run_and_approve_director_review"
    elif report["audio_visual_sync_review"] != "approved":
        report["next_action"] = "run_and_approve_audio_visual_sync"
    else:
        report["next_action"] = "assemble"
    report["note"] = "Assembly is blocked until continuity, visual quality, director and audio-visual synchronization reviews are explicitly approved by a human."
    return report

@router.post("/pipeline/plans/{plan_id}/identity-references", status_code=201)
def save_plan_identity_references(plan_id: str, data: PlanIdentityReferenceBatch, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    profiles = []
    for item in data.references:
        if not account_media_url_owned(item.reference_image_url, user["id"]):
            raise HTTPException(404, "Identity reference image is not available to this account.")
        profiles.append({"profile_id": uuid.uuid4().hex, "entity_type": item.entity_type,
            "name": item.name, "reference_image_url": item.reference_image_url,
            "description": item.description, "visual_attributes": item.visual_attributes, "status": "active"})
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        store.replace_plan_artifacts(user["id"], plan_id, "identity_reference", profiles, time.time())
        store.delete_plan_artifacts(user["id"], plan_id, "continuity_review")
    else:
        with db() as c:
            c.execute("DELETE FROM plan_identity_refs WHERE user_id=? AND plan_id=?", (user["id"], plan_id))
            for profile in profiles:
                c.execute("INSERT INTO plan_identity_refs(id,user_id,plan_id,profile_json,created_at) VALUES(?,?,?,?,?)",
                          (profile["profile_id"], user["id"], plan_id, json.dumps(profile), time.time()))
            c.execute("DELETE FROM plan_continuity_reviews WHERE user_id=? AND plan_id=?", (user["id"], plan_id))
    return {"plan_id": plan_id, "references_saved": len(profiles), "references": profiles,
            "note": "Changing canonical references resets previous continuity approval."}


@router.get("/pipeline/plans/{plan_id}/identity-references")
def list_plan_identity_references(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        profiles = store.list_plan_artifacts(user["id"], plan_id, "identity_reference")
    else:
        with db() as c:
            rows = c.execute("SELECT profile_json FROM plan_identity_refs WHERE user_id=? AND plan_id=? ORDER BY created_at",
                             (user["id"], plan_id)).fetchall()
        profiles = [json.loads(row["profile_json"]) for row in rows]
    return {"plan_id": plan_id, "references": profiles}


@router.post("/pipeline/plans/{plan_id}/continuity-review", status_code=201)
def run_plan_continuity_review(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not inspect_plan_jobs(plan_id, jobs).get("ready"):
        raise HTTPException(409, "All planned shots must finish successfully before continuity review.")
    with db() as c:
        rows = c.execute("SELECT profile_json FROM plan_identity_refs WHERE user_id=? AND plan_id=? ORDER BY created_at",
                         (user["id"], plan_id)).fetchall()
    profiles = [json.loads(row["profile_json"]) for row in rows]
    if not profiles:
        raise HTTPException(409, "Add at least one canonical identity reference before continuity review.")
    from .video_continuity import scan_video, VideoContinuityError
    shot_reports = []
    try:
        ordered = sorted(jobs, key=lambda row: int((row["payload"].get("shot") or {}).get("order", 0)))
        for row in ordered:
            video_url = (row.get("result") or {}).get("video_url")
            if not video_url:
                raise HTTPException(409, "A completed shot is missing its local video URL.")
            report = scan_video(video_url, profiles, sample_interval=2, threshold=65)
            comparison_errors = [
                comparison for frame in report.get("frames", [])
                for comparison in frame.get("comparisons", [])
                if comparison.get("error")
            ]
            if comparison_errors:
                raise HTTPException(422, "Continuity scan could not compare every canonical reference. Check that all reference images exist and are readable under /media/.")
            shot_reports.append({"shot_id": (row["payload"].get("shot") or {}).get("shot_id"),
                                 "video_url": video_url, "scan": report})
    except VideoContinuityError as exc:
        raise HTTPException(422, str(exc)) from exc
    flags = sum(item["scan"].get("flagged_comparisons", 0) for item in shot_reports)
    review_id = uuid.uuid4().hex
    report = {"review_id": review_id, "plan_id": plan_id, "shots_reviewed": len(shot_reports),
        "references_checked": len(profiles), "flagged_comparisons": flags,
        "status": "awaiting_human_approval", "shots": shot_reports, "source_manifest": _quality_source_manifest(jobs),
        "limitations": ["Sampled frames only; unsampled changes may be missed.",
                        "A clean scan does not prove identity continuity.",
                        "Human review is required before final assembly."]}
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "continuity_review", review_id, report, report["status"], now)
    else:
        with db() as c:
            c.execute("INSERT INTO plan_continuity_reviews(id,user_id,plan_id,report_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                      (review_id, user["id"], plan_id, json.dumps(report), report["status"], now, now))
    return report


@router.get("/pipeline/plans/{plan_id}/continuity-review")
def get_plan_continuity_review(plan_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "continuity_review")
        if row:
            report = dict(row["payload"]); report["status"] = row["status"]
    else:
        with db() as c:
            row = c.execute("SELECT report_json,status FROM plan_continuity_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
        if report: report["status"] = row["status"]
    if not row:
        raise HTTPException(404, "No continuity review exists for this plan.")
    return report


@router.post("/pipeline/plans/{plan_id}/continuity-review/approve")
def approve_plan_continuity_review(plan_id: str, data: ContinuityApproval, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "continuity_review")
        if not row: raise HTTPException(404, "No continuity review exists for this plan.")
        report = dict(row["payload"]); status = row["status"]; artifact_id = row["id"]
        if status != "awaiting_human_approval": raise HTTPException(409, "The latest continuity review is not awaiting approval.")
        if report.get("flagged_comparisons", 0) and not data.acknowledge_flags:
            raise HTTPException(409, "Acknowledge flagged comparisons after reviewing them.")
        report.update({"status":"approved","approval_note":data.note,"approved_at":time.time()})
        if not _update_plan_artifact(user["id"], plan_id, "continuity_review", artifact_id, report, "approved", time.time()):
            raise HTTPException(409, "Continuity review changed; reload and retry.")
    else:
        with db() as c:
            row = c.execute("SELECT id,report_json,status FROM plan_continuity_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
            if not row: raise HTTPException(404, "No continuity review exists for this plan.")
            if row["status"] != "awaiting_human_approval": raise HTTPException(409, "The latest continuity review is not awaiting approval.")
            report = json.loads(row["report_json"])
            if report.get("flagged_comparisons", 0) and not data.acknowledge_flags:
                raise HTTPException(409, "Acknowledge flagged comparisons after reviewing them.")
            report["status"] = "approved"; report["approval_note"] = data.note; report["approved_at"] = time.time()
            c.execute("UPDATE plan_continuity_reviews SET report_json=?,status='approved',updated_at=?,approved_by=?,approval_note=? WHERE id=? AND user_id=?",
                      (json.dumps(report), time.time(), user["id"], data.note, row["id"], user["id"]))
    return {"plan_id": plan_id, "review_id": row["id"], "status": "approved"}


def _quality_source_manifest(jobs: list[dict]) -> list[dict]:
    try:
        return _source_manifest(jobs)
    except QualityReviewError as exc:
        raise HTTPException(409, "A reviewed source asset is missing or changed; run the quality review again.") from exc


@router.post("/pipeline/plans/{plan_id}/quality-review", status_code=201)
def run_plan_quality_review(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        report = inspect_plan_quality(plan_id, jobs)
    except QualityReviewError as exc:
        raise HTTPException(409, str(exc)) from exc
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "quality_review", report["review_id"], report, report["status"], now)
    else:
        with db() as c:
            c.execute("INSERT INTO plan_quality_reviews(id,user_id,plan_id,report_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                      (report["review_id"], user["id"], plan_id, json.dumps(report), report["status"], now, now))
    return report


@router.get("/pipeline/plans/{plan_id}/quality-review")
def get_plan_quality_review(plan_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        report = dict(row["payload"]) if row else None
        if report: report["status"] = row["status"]
    else:
        with db() as c:
            row = c.execute("SELECT report_json,status FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
        if report: report["status"] = row["status"]
    if not row: raise HTTPException(404, "No visual quality review exists for this plan.")
    return report


@router.post("/pipeline/plans/{plan_id}/quality-review/approve")
def approve_plan_quality_review(plan_id: str, data: QualityReviewApproval, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        if not row: raise HTTPException(404, "Run a visual quality review before approval.")
        if row["status"] == "blocked": raise HTTPException(409, "Critical visual defects must be repaired and reviewed again; this report cannot be approved.")
        if row["status"] != "awaiting_human_approval": raise HTTPException(409, "This quality review is not awaiting approval.")
        current_jobs = _account_plan_jobs(plan_id, user["id"])
        report = dict(row["payload"])
        if report.get("source_manifest") != _quality_source_manifest(current_jobs):
            raise HTTPException(409, "The shot media changed after this review. Run a new visual quality review before approval.")
        report.update({"status":"approved","approval_note":data.note,"approved_at":time.time()})
        if not _update_plan_artifact(user["id"], plan_id, "quality_review", row["id"], report, "approved", time.time()):
            raise HTTPException(409, "Quality review changed; reload and retry.")
        return {"plan_id":plan_id,"review_id":row["id"],"status":"approved"}
    with db() as c:
        row = c.execute("SELECT id,report_json,status FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                        (user["id"], plan_id)).fetchone()
        if not row:
            raise HTTPException(404, "Run a visual quality review before approval.")
        if row["status"] == "blocked":
            raise HTTPException(409, "Critical visual defects must be repaired and reviewed again; this report cannot be approved.")
        if row["status"] != "awaiting_human_approval":
            raise HTTPException(409, "This quality review is not awaiting approval.")
        current_jobs = _account_plan_jobs(plan_id, user["id"])
        report = json.loads(row["report_json"])
        if report.get("source_manifest") != _quality_source_manifest(current_jobs):
            raise HTTPException(409, "The shot media changed after this review. Run a new visual quality review before approval.")
        now = time.time()
        c.execute("UPDATE plan_quality_reviews SET status='approved',updated_at=?,approved_by=?,approval_note=? WHERE id=? AND user_id=? AND plan_id=?",
                  (now, user["id"], data.note, row["id"], user["id"], plan_id))
    return {"plan_id": plan_id, "review_id": row["id"], "status": "approved"}


@router.post("/pipeline/plans/{plan_id}/repair-tasks", status_code=201)
def create_plan_repair_tasks(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        review = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        ref_rows = _list_plan_records(user["id"], plan_id, "identity_reference")
        report = dict(review["payload"]) if review else None
        references = [row["payload"] for row in ref_rows]
    else:
        with db() as c:
            review = c.execute("SELECT id,report_json,status FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                               (user["id"], plan_id)).fetchone()
            ref_rows = c.execute("SELECT profile_json FROM plan_identity_refs WHERE user_id=? AND plan_id=? ORDER BY created_at",
                                 (user["id"], plan_id)).fetchall()
        report = json.loads(review["report_json"]) if review else None
        references = [json.loads(row["profile_json"]) for row in ref_rows]
    if not review:
        raise HTTPException(409, "Run a visual quality review before preparing repair tasks.")
    if report.get("source_manifest") != _quality_source_manifest(jobs):
        raise HTTPException(409, "Shot media changed after quality review. Run a fresh review before preparing repairs.")
    prepared = build_repair_tasks(plan_id, jobs, report, references)
    now = time.time()
    for task in prepared["tasks"]:
        if cloud:
            _save_plan_record(user["id"], plan_id, "repair_task", task["task_id"], task, task["status"], now)
        else:
            with db() as c:
                c.execute("INSERT INTO plan_repair_tasks(id,user_id,plan_id,task_json,status,created_at) VALUES(?,?,?,?,?,?)",
                          (task["task_id"], user["id"], plan_id, json.dumps(task), task["status"], now))
    return prepared


@router.get("/pipeline/plans/{plan_id}/repair-tasks")
def list_plan_repair_tasks(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        rows = _list_plan_records(user["id"], plan_id, "repair_task")
        tasks = [row["payload"] for row in rows]
    else:
        with db() as c:
            rows = c.execute("SELECT task_json FROM plan_repair_tasks WHERE user_id=? AND plan_id=? ORDER BY created_at, id",
                             (user["id"], plan_id)).fetchall()
        tasks = [json.loads(row["task_json"]) for row in rows]
    return {"plan_id": plan_id, "tasks_created": len(tasks), "tasks": tasks,
            "status": "prepared_for_human_review" if tasks else "no_tasks",
            "note": "Prepared briefs do not generate or replace footage."}


@router.post("/pipeline/plans/{plan_id}/repair-tasks/{task_id}/submit", status_code=202)
def submit_plan_repair_task(plan_id: str, task_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not settings.video_api_key:
        raise HTTPException(503, "Configure HIFIELD_VIDEO_API_KEY before submitting paid Kling repair generation.")
    if not settings.public_base_url.startswith("https://"):
        raise HTTPException(503, "Configure HIFIELD_PUBLIC_BASE_URL with the public HTTPS media origin before submitting repairs.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        row = _get_plan_record(user["id"], plan_id, "repair_task", task_id)
        task = dict(row["payload"]) if row else None
        task_status = row["status"] if row else None
        quality = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        quality_report = dict(quality["payload"]) if quality else None
    else:
        with db() as c:
            row = c.execute("SELECT task_json,status FROM plan_repair_tasks WHERE id=? AND user_id=? AND plan_id=?",
                            (task_id, user["id"], plan_id)).fetchone()
            quality = c.execute("SELECT report_json FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                (user["id"], plan_id)).fetchone()
        task = json.loads(row["task_json"]) if row else None
        task_status = row["status"] if row else None
        quality_report = json.loads(quality["report_json"]) if quality else None
    if not task:
        raise HTTPException(404, "Repair task not found.")
    if task_status not in ("prepared_for_human_review", "failed"):
        raise HTTPException(409, "This repair task has already been submitted or is awaiting review.")
    if not quality_report:
        raise HTTPException(409, "Run a fresh visual quality review before submitting this repair.")
    if quality_report.get("source_manifest") != _quality_source_manifest(jobs):
        raise HTTPException(409, "The source footage changed after quality review. Review it again before repair submission.")
    if not task.get("canonical_references"):
        raise HTTPException(409, "Save at least one canonical identity reference before submitting repair generation.")
    job_id, now = uuid.uuid4().hex, time.time()
    job_payload = {"plan_id": plan_id, "repair_task_id": task_id, "repair_task": task}
    if cloud:
        from . import supabase_platform_store as store
        store.enqueue_job(job_id, user["id"], "orchestrator_repair", job_payload, now)
    else:
        with db() as c:
            c.execute("INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                      (job_id, user["id"], "orchestrator_repair", json.dumps(job_payload), "queued", now, now))
    task.update({"status": "queued", "generation_submitted": True, "queue_job_id": job_id})
    if cloud:
        if not _update_plan_artifact(user["id"], plan_id, "repair_task", task_id, task, "queued", now):
            raise HTTPException(409, "Repair task changed during submission; reload and retry.")
    else:
        with db() as c:
            c.execute("UPDATE plan_repair_tasks SET task_json=?,status=? WHERE id=? AND user_id=?",
                      (json.dumps(task), "queued", task_id, user["id"]))
    return {"plan_id": plan_id, "task_id": task_id, "job_id": job_id, "status": "queued",
            "note": "Kling Omni repair queued. The autonomous Hifield worker must be running; provider charges may apply."}


@router.post("/pipeline/plans/{plan_id}/repair-tasks/{task_id}/evaluate")
def evaluate_plan_repair_task(plan_id: str, task_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        row = _get_plan_record(user["id"], plan_id, "repair_task", task_id)
        task = dict(row["payload"]) if row else None
        task_status = row["status"] if row else None
        refs = _list_plan_records(user["id"], plan_id, "identity_reference")
        profiles = [item["payload"] for item in refs]
    else:
        with db() as c:
            row = c.execute("SELECT task_json,status FROM plan_repair_tasks WHERE id=? AND user_id=? AND plan_id=?",
                            (task_id, user["id"], plan_id)).fetchone()
            refs = c.execute("SELECT profile_json FROM plan_identity_refs WHERE user_id=? AND plan_id=? ORDER BY created_at",
                             (user["id"], plan_id)).fetchall()
        task = json.loads(row["task_json"]) if row else None
        task_status = row["status"] if row else None
        profiles = [json.loads(item["profile_json"]) for item in refs]
    if not task:
        raise HTTPException(404, "Repair task not found.")
    if task_status != "replacement_ready_for_review" or not task.get("replacement_video_url"):
        raise HTTPException(409, "A completed replacement video is required before evaluation.")
    wanted = {item.get("reference_image_url") for item in task.get("canonical_references", [])}
    profiles = [item for item in profiles if item.get("reference_image_url") in wanted and item.get("status", "active") == "active"]
    if not profiles:
        raise HTTPException(409, "The task's canonical identity references are no longer active.")
    try:
        report = evaluate_replacement_video(task["replacement_video_url"], profiles,
            task.get("neighbor_reference_urls") or [], focus_timestamp=task.get("target_timestamp_seconds"))
    except VideoContinuityError as exc:
        raise HTTPException(422, str(exc)) from exc
    task["evaluation"] = report
    task["status"] = "awaiting_human_approval"
    task["replacement_approved"] = False
    now = time.time()
    if cloud:
        if not _update_plan_artifact(user["id"], plan_id, "repair_task", task_id, task, task["status"], now):
            raise HTTPException(409, "Repair task changed during evaluation; reload and retry.")
    else:
        with db() as c:
            c.execute("UPDATE plan_repair_tasks SET task_json=?,status=? WHERE id=? AND user_id=?",
                      (json.dumps(task)[:100000], task["status"], task_id, user["id"]))
    return {"task_id": task_id, "status": task["status"], "evaluation": report,
            "note": "Evaluation is advisory. Human approval is required before the source shot is replaced."}


@router.post("/pipeline/plans/{plan_id}/repair-tasks/{task_id}/approve")
def approve_plan_repair_task(plan_id: str, task_id: str, data: RepairApproval, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        row = _get_plan_record(user["id"], plan_id, "repair_task", task_id)
        task = dict(row["payload"]) if row else None
        task_status = row["status"] if row else None
    else:
        with db() as c:
            row = c.execute("SELECT task_json,status FROM plan_repair_tasks WHERE id=? AND user_id=? AND plan_id=?",
                            (task_id, user["id"], plan_id)).fetchone()
        task = json.loads(row["task_json"]) if row else None
        task_status = row["status"] if row else None
    if not task:
        raise HTTPException(404, "Repair task not found.")
    if task_status != "awaiting_human_approval" or not task.get("evaluation"):
        raise HTTPException(409, "Evaluate the replacement before approving it.")
    evaluation = task["evaluation"]
    has_flags = bool(evaluation.get("flagged_identity_checks") or evaluation.get("flagged_neighbor_boundaries"))
    if (evaluation.get("status") != "screened" or has_flags) and not data.acknowledge_flags:
        raise HTTPException(409, "Review flagged or uncertain checks and explicitly acknowledge them before approval.")
    if cloud:
        from . import supabase_platform_store as store
        source = next((item for item in store.list_jobs(user["id"], "orchestrator_shot")
                       if item.get("id") == task["source_job_id"]), None)
        result = (source or {}).get("result") or {}
        source_status = (source or {}).get("status")
    else:
        with db() as c:
            source = c.execute("SELECT result,status FROM jobs WHERE id=? AND user_id=? AND kind='orchestrator_shot'",
                               (task["source_job_id"], user["id"])).fetchone()
        result = json.loads(source["result"] or "{}") if source else {}
        source_status = source["status"] if source else None
    if not source or source_status != "succeeded":
        raise HTTPException(409, "The original shot job is no longer available.")
    if result.get("video_url") != task.get("source_video_url"):
        raise HTTPException(409, "The source shot changed after this repair was prepared. Prepare a new repair task.")
    replacement = task.get("replacement_video_url")
    if not isinstance(replacement, str) or not account_media_url_owned(replacement, user["id"]):
        raise HTTPException(409, "The replacement media is not available to this account.")
    task.update({"original_video_url": result["video_url"], "replacement_approved": True,
                 "status": "approved_replacement", "approval_note": data.note, "approved_at": time.time()})
    result.update({"video_url": replacement, "original_video_url": task["source_video_url"], "repair_task_id": task_id})
    if cloud:
        if not store.update_job_result(task["source_job_id"], user["id"], result, time.time()):
            raise HTTPException(409, "The original shot job changed during repair approval; reload and retry.")
    else:
        with db() as c:
            c.execute("UPDATE jobs SET result=?,updated_at=? WHERE id=? AND user_id=?",
                      (json.dumps(result), time.time(), task["source_job_id"], user["id"]))
            c.execute("UPDATE plan_repair_tasks SET task_json=?,status=? WHERE id=? AND user_id=?",
                      (json.dumps(task)[:100000], task["status"], task_id, user["id"]))
            c.execute("UPDATE plan_quality_reviews SET status='superseded_by_repair',updated_at=? WHERE user_id=? AND plan_id=?",
                      (time.time(), user["id"], plan_id))
            c.execute("UPDATE plan_continuity_reviews SET status='superseded_by_repair',updated_at=? WHERE user_id=? AND plan_id=?",
                      (time.time(), user["id"], plan_id))
    if cloud:
        if not _update_plan_artifact(user["id"], plan_id, "repair_task", task_id, task, task["status"], time.time()):
            raise HTTPException(409, "Repair task changed during approval; reload and retry.")
        for artifact_type in ("quality_review", "continuity_review"):
            review = _latest_plan_artifact(user["id"], plan_id, artifact_type)
            if review:
                _update_plan_artifact(user["id"], plan_id, artifact_type, review["id"],
                                      review["payload"], "superseded_by_repair", time.time())
    return {"plan_id": plan_id, "task_id": task_id, "shot_id": task["shot_id"],
            "status": "approved_replacement", "replacement_video_url": replacement,
            "next_action": "Run fresh continuity and visual quality reviews, then approve both before assembly."}


@router.post("/pipeline/plans/{plan_id}/director-review", status_code=201)
def run_plan_director_review(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not inspect_plan_jobs(plan_id, jobs).get("ready"):
        raise HTTPException(409, "All planned shots must succeed before the director review.")
    if _supabase_platform_data_enabled():
        quality_row = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        continuity_row = _latest_plan_artifact(user["id"], plan_id, "continuity_review")
        audio_rows = _audio_asset_rows(user["id"], plan_id)
    else:
        with db() as c:
            quality_row = c.execute("SELECT report_json FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"], plan_id)).fetchone()
            continuity_row = c.execute("SELECT report_json FROM plan_continuity_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"], plan_id)).fetchone()
            audio_rows = c.execute("SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? ORDER BY created_at", (user["id"], plan_id)).fetchall()
    try:
        report = build_director_report(
            plan_id, jobs,
            (dict(quality_row["payload"]) if _supabase_platform_data_enabled() and quality_row else json.loads(quality_row["report_json"]) if quality_row else None),
            (dict(continuity_row["payload"]) if _supabase_platform_data_enabled() and continuity_row else json.loads(continuity_row["report_json"]) if continuity_row else None),
            ([row["payload"] for row in audio_rows] if _supabase_platform_data_enabled()
             else [json.loads(row["asset_json"]) for row in audio_rows]),
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    report["review_id"] = uuid.uuid4().hex
    report["source_manifest"] = _quality_source_manifest(jobs)
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "director_review", report["review_id"], report, report["status"], now)
    else:
        with db() as c:
            c.execute("INSERT INTO plan_director_reviews(id,user_id,plan_id,report_json,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                      (report["review_id"], user["id"], plan_id, json.dumps(report), report["status"], now, now))
    return report


@router.get("/pipeline/plans/{plan_id}/director-review")
def get_plan_director_review(plan_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        report = dict(row["payload"]) if row else None
        if report: report["status"] = row["status"]
    else:
        with db() as c:
            row = c.execute("SELECT report_json,status FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
        if report: report["status"] = row["status"]
    if not row: raise HTTPException(404, "No director review exists for this plan.")
    return report


@router.post("/pipeline/plans/{plan_id}/director-review/approve")
def approve_plan_director_review(plan_id: str, data: DirectorReviewApproval, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs: raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        if not row: raise HTTPException(404, "Run the film-level director review first.")
        if row["status"] != "awaiting_human_approval": raise HTTPException(409, "The latest director review is not awaiting approval.")
        report = dict(row["payload"])
        if report.get("source_manifest") != _quality_source_manifest(jobs):
            raise HTTPException(409, "The shot media changed after the director review. Run a fresh director review.")
        report.update({"status":"approved","approval_note":data.note,"approved_at":time.time()})
        if not _update_plan_artifact(user["id"], plan_id, "director_review", row["id"], report, "approved", time.time()):
            raise HTTPException(409, "Director review changed; reload and retry.")
        return {"plan_id":plan_id,"review_id":row["id"],"status":"approved"}
    with db() as c:
        row = c.execute("SELECT id,report_json,status FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                        (user["id"], plan_id)).fetchone()
        if not row:
            raise HTTPException(404, "Run the film-level director review first.")
        if row["status"] != "awaiting_human_approval":
            raise HTTPException(409, "The latest director review is not awaiting approval.")
        report = json.loads(row["report_json"])
        if report.get("source_manifest") != _quality_source_manifest(jobs):
            raise HTTPException(409, "The shot media changed after the director review. Run a fresh director review.")
        report["status"] = "approved"
        report["approval_note"] = data.note
        report["approved_at"] = time.time()
        c.execute("UPDATE plan_director_reviews SET report_json=?,status='approved',updated_at=?,approved_by=?,approval_note=? WHERE id=? AND user_id=?",
                  (json.dumps(report), time.time(), user["id"], data.note, row["id"], user["id"]))
    return {"plan_id": plan_id, "review_id": row["id"], "status": "approved"}


def _approved_release_manifest(plan_id: str, user_id: str, jobs: list[dict]) -> str:
    manifest = _quality_source_manifest(jobs)
    checks = [
        ("plan_director_reviews", "Film-level director review"),
        ("plan_continuity_reviews", "Continuity review"),
        ("plan_quality_reviews", "Visual quality review"),
    ]
    type_map = {"plan_director_reviews":"director_review","plan_continuity_reviews":"continuity_review","plan_quality_reviews":"quality_review"}
    for table, label in checks:
        if _supabase_platform_data_enabled():
            row = _latest_plan_artifact(user_id, plan_id, type_map[table])
            report = dict(row["payload"]) if row else None
            status = row["status"] if row else None
        else:
            with db() as c:
                row = c.execute(f"SELECT status,report_json FROM {table} WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                (user_id, plan_id)).fetchone()
            report = json.loads(row["report_json"]) if row else None
            status = row["status"] if row else None
        if not row or status != "approved":
            raise HTTPException(409, f"{label} must be approved before creating or rendering alternative cuts.")
        if report.get("source_manifest") != manifest:
            raise HTTPException(409, f"{label} approval is stale. Rerun the release review.")
    return manifest


@router.post("/pipeline/plans/{plan_id}/semantic-review", status_code=201)
def run_plan_semantic_review(plan_id: str, user=Depends(current_user)):
    """Analyze representative frames from completed shots using the configured vision model."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not inspect_plan_jobs(plan_id, jobs).get("ready"):
        raise HTTPException(409, "All planned shots must succeed before semantic film analysis.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        director = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
        director = json.loads(row["report_json"]) if row else None
    if not row: raise HTTPException(409, "Run the film-level director review before semantic analysis.")
    manifest = _quality_source_manifest(jobs)
    if director.get("source_manifest") != manifest:
        raise HTTPException(409, "Source footage changed after director review. Run a fresh director review.")
    shots = director.get("shot_sequence") or []
    try:
        report = build_film_semantic_report(shots)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    report.update({"review_id":uuid.uuid4().hex,"plan_id":plan_id,"source_manifest":manifest,
                   "vision_model":settings.vision_model})
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "semantic_review", report["review_id"], report, report.get("status", "complete"), now)
    else:
        with db() as c:
            c.execute("INSERT INTO plan_semantic_reviews(id,user_id,plan_id,report_json,created_at) VALUES(?,?,?,?,?)",
                      (report["review_id"],user["id"],plan_id,json.dumps(report),now))
    return report


@router.get("/pipeline/plans/{plan_id}/semantic-review")
def get_plan_semantic_review(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "semantic_review")
        report = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT report_json FROM plan_semantic_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"],plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
    if not row: raise HTTPException(404, "No semantic film review exists for this plan.")
    if report.get("source_manifest") != _quality_source_manifest(jobs):
        report["status"]="stale"
    return report


@router.post("/pipeline/plans/{plan_id}/story-intelligence", status_code=201)
def run_plan_story_intelligence(plan_id: str, user=Depends(current_user)):
    """Combine the latest approved-source director sequence and semantic evidence into a story-flow audit."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _quality_source_manifest(jobs)
    if _supabase_platform_data_enabled():
        director_row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        semantic_row = _latest_plan_artifact(user["id"], plan_id, "semantic_review")
        audio_rows = []
        director = dict(director_row["payload"]) if director_row else None
        semantic = dict(semantic_row["payload"]) if semantic_row else None
    else:
        with db() as c:
            director_row = c.execute("SELECT report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                     (user["id"], plan_id)).fetchone()
            semantic_row = c.execute("SELECT report_json FROM plan_semantic_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                     (user["id"], plan_id)).fetchone()
            audio_rows = c.execute("SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue' ORDER BY created_at",
                                   (user["id"], plan_id)).fetchall()
        director = json.loads(director_row["report_json"]) if director_row else None
        semantic = json.loads(semantic_row["report_json"]) if semantic_row else None
    if not director_row or not semantic_row:
        raise HTTPException(409, "Run the film-level director review and cinematic analysis first.")
    if director.get("source_manifest") != manifest or semantic.get("source_manifest") != manifest:
        raise HTTPException(409, "Source footage changed after an earlier review. Refresh director and cinematic reviews.")
    try:
        report = build_story_intelligence_report(
            director, semantic, [json.loads(row["asset_json"]) for row in audio_rows]
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    report.update({"review_id":uuid.uuid4().hex,"plan_id":plan_id,"source_manifest":manifest})
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "story_intelligence", report["review_id"], report, report.get("status", "complete"), now)
    else:
        with db() as c:
            c.execute("INSERT INTO plan_story_intelligence(id,user_id,plan_id,report_json,source_manifest,created_at) VALUES(?,?,?,?,?,?)",
                      (report["review_id"],user["id"],plan_id,json.dumps(report),manifest,now))
    return report


@router.get("/pipeline/plans/{plan_id}/story-intelligence")
def get_plan_story_intelligence(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "story_intelligence")
        report = dict(row["payload"]) if row else None
        source_manifest = report.get("source_manifest") if report else None
    else:
        with db() as c:
            row = c.execute("SELECT report_json,source_manifest FROM plan_story_intelligence WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"],plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
        source_manifest = row["source_manifest"] if row else None
    if not row: raise HTTPException(404, "No film-level story intelligence report exists for this plan.")
    if source_manifest != _quality_source_manifest(jobs):
        report["status"] = "stale"
    return report


@router.post("/pipeline/plans/{plan_id}/script-verification", status_code=201)
def run_plan_script_verification(plan_id: str, data: ScriptFilmVerificationRequest, user=Depends(current_user)):
    """Compare supplied screenplay requirements with current sampled footage and shot audio."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not inspect_plan_jobs(plan_id, jobs).get("ready"):
        raise HTTPException(409, "All planned shots must succeed before script-to-film verification.")
    manifest = _quality_source_manifest(jobs)
    if _supabase_platform_data_enabled():
        director_row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        semantic_row = _latest_plan_artifact(user["id"], plan_id, "semantic_review")
        audio_rows = []
        director = dict(director_row["payload"]) if director_row else None
        semantic = dict(semantic_row["payload"]) if semantic_row else None
    else:
        with db() as c:
            director_row = c.execute(
                "SELECT report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
            semantic_row = c.execute(
                "SELECT report_json FROM plan_semantic_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
            audio_rows = c.execute(
                "SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue' ORDER BY created_at",
                (user["id"], plan_id),
            ).fetchall()
        director = json.loads(director_row["report_json"]) if director_row else None
        semantic = json.loads(semantic_row["report_json"]) if semantic_row else None
    if not director_row or not semantic_row:
        raise HTTPException(409, "Run the film-level director review and multi-frame cinematic analysis first.")
    if director.get("source_manifest") != manifest or semantic.get("source_manifest") != manifest:
        raise HTTPException(409, "Source footage changed after an earlier review. Refresh director and cinematic reviews.")
    try:
        report = build_script_verification_report(
            director, semantic, data.screenplay_text,
            data.scene_requirements,
            [json.loads(row["asset_json"]) for row in audio_rows],
            include_audio_transcription=data.include_audio_transcription,
        )
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    report.update({
        "review_id": uuid.uuid4().hex, "plan_id": plan_id,
        "source_manifest": manifest, "vision_model": settings.vision_model,
    })
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "script_verification", report["review_id"], report, report.get("status", "complete"), now)
    else:
        with db() as c:
            c.execute(
                "INSERT INTO plan_script_verifications(id,user_id,plan_id,report_json,source_manifest,created_at) VALUES(?,?,?,?,?,?)",
                (report["review_id"], user["id"], plan_id, json.dumps(report), manifest, now),
            )
    return report


@router.get("/pipeline/plans/{plan_id}/script-verification")
def get_plan_script_verification(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "script_verification")
        report = dict(row["payload"]) if row else None
        source_manifest = report.get("source_manifest") if report else None
    else:
        with db() as c:
            row = c.execute(
                "SELECT report_json,source_manifest FROM plan_script_verifications WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
        report = json.loads(row["report_json"]) if row else None
        source_manifest = row["source_manifest"] if row else None
    if not row: raise HTTPException(404, "No script-to-film verification exists for this plan.")
    if source_manifest != _quality_source_manifest(jobs):
        report["status"] = "stale"
    return report


@router.post("/pipeline/plans/{plan_id}/script-repair-tasks", status_code=201)
def create_plan_script_repair_tasks(plan_id: str, user=Depends(current_user)):
    """Turn the latest script-fidelity visual findings into review-gated repair tasks."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _quality_source_manifest(jobs)
    cloud = _supabase_platform_data_enabled()
    if cloud:
        verification = _latest_plan_artifact(user["id"], plan_id, "script_verification")
        quality = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        ref_rows = _list_plan_records(user["id"], plan_id, "identity_reference")
        existing_rows = _list_plan_records(user["id"], plan_id, "repair_task")
        verification_report = dict(verification["payload"]) if verification else None
        quality_report = dict(quality["payload"]) if quality else None
        references = [row["payload"] for row in ref_rows]
    else:
        with db() as c:
            verification = c.execute("SELECT id,report_json,source_manifest FROM plan_script_verifications WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                     (user["id"], plan_id)).fetchone()
            quality = c.execute("SELECT report_json FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                (user["id"], plan_id)).fetchone()
            ref_rows = c.execute("SELECT profile_json FROM plan_identity_refs WHERE user_id=? AND plan_id=? ORDER BY created_at",
                                 (user["id"], plan_id)).fetchall()
            existing_rows = c.execute("SELECT task_json FROM plan_repair_tasks WHERE user_id=? AND plan_id=?",
                                      (user["id"], plan_id)).fetchall()
        verification_report = json.loads(verification["report_json"]) if verification else None
        quality_report = json.loads(quality["report_json"]) if quality else None
        references = [json.loads(row["profile_json"]) for row in ref_rows]
    if not verification:
        raise HTTPException(409, "Run script-to-film verification before creating screenplay-directed repairs.")
    verification_manifest = verification_report.get("source_manifest") if cloud else verification["source_manifest"]
    if verification_manifest != manifest:
        raise HTTPException(409, "The screenplay verification is stale because source footage changed. Rerun verification.")
    if not quality_report or quality_report.get("source_manifest") != manifest:
        raise HTTPException(409, "Run a fresh visual quality review for the current footage before preparing repair tasks.")
    references = [item for item in references if item.get("status", "active") == "active" and item.get("reference_image_url")]
    if not references:
        raise HTTPException(409, "Save at least one active canonical character or prop reference before preparing repair tasks.")
    report = dict(verification_report)
    report["review_id"] = verification["id"]
    existing_review_ids = set()
    for row in existing_rows:
        try:
            prior = row["payload"] if cloud else json.loads(row["task_json"])
            if prior.get("script_verification_id"):
                existing_review_ids.add(prior["script_verification_id"])
        except (TypeError, ValueError):
            continue
    if verification["id"] in existing_review_ids:
        tasks = [(row["payload"] if cloud else json.loads(row["task_json"])) for row in existing_rows]
        tasks = [item for item in tasks if item.get("script_verification_id") == verification["id"]]
        return {"plan_id": plan_id, "tasks_created": len(tasks), "tasks": tasks,
                "status": "already_prepared", "note": "Tasks for this verification already exist; no duplicate tasks were created."}
    try:
        prepared = build_script_repair_tasks(plan_id, jobs, report, references)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    now = time.time()
    for task in prepared["tasks"]:
        task["script_verification_id"] = verification["id"]
        if cloud:
            _save_plan_record(user["id"], plan_id, "repair_task", task["task_id"], task, task["status"], now)
        else:
            with db() as c:
                c.execute("INSERT INTO plan_repair_tasks(id,user_id,plan_id,task_json,status,created_at) VALUES(?,?,?,?,?,?)",
                          (task["task_id"], user["id"], plan_id, json.dumps(task), task["status"], now))
    prepared["script_verification_id"] = verification["id"]
    prepared["note"] += " Existing repair submission, evaluation and human-approval gates remain in force."
    return prepared


@router.post("/pipeline/plans/{plan_id}/final-cut-review", status_code=201)
def run_plan_final_cut_review(plan_id: str, user=Depends(current_user)):
    """Build dialogue-aware editorial recommendations without mutating the approved EDL."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    if not inspect_plan_jobs(plan_id, jobs).get("ready"):
        raise HTTPException(409, "All planned shots must succeed before final-cut analysis.")
    if _supabase_platform_data_enabled():
        director_row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        audio_rows = _audio_asset_rows(user["id"], plan_id, {"dialogue"})
        director_report = dict(director_row["payload"]) if director_row else None
    else:
        with db() as c:
            director_row = c.execute(
                "SELECT report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
            audio_rows = c.execute(
                "SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue' ORDER BY created_at",
                (user["id"], plan_id),
            ).fetchall()
        director_report = json.loads(director_row["report_json"]) if director_row else None
    if not director_row:
        raise HTTPException(409, "Run the film-level director review before final-cut analysis.")
    if director_report.get("source_manifest") != _quality_source_manifest(jobs):
        raise HTTPException(409, "The source footage changed after director review. Run a fresh director review.")
    try:
        dialogue_assets = ([row["payload"] for row in audio_rows] if _supabase_platform_data_enabled()
                           else [json.loads(row["asset_json"]) for row in audio_rows])
        report = build_final_cut_report(director_report, dialogue_assets)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    report["plan_id"] = plan_id
    report["source_manifest"] = _quality_source_manifest(jobs)
    report["review_id"] = uuid.uuid4().hex
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "final_cut_review", report["review_id"], report, "complete")
    else:
        with db() as c:
            c.execute("INSERT INTO plan_final_cut_reviews(id,user_id,plan_id,report_json,source_manifest,created_at) VALUES(?,?,?,?,?,?)",
                      (report["review_id"], user["id"], plan_id, json.dumps(report), report["source_manifest"], time.time()))
    return report


@router.get("/pipeline/plans/{plan_id}/final-cut-review")
def get_plan_final_cut_review(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_record_row(user["id"], plan_id, "final_cut_review")
        report = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT report_json FROM plan_final_cut_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                            (user["id"], plan_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
    if not row:
        raise HTTPException(404, "No final-cut review snapshot exists for this plan.")
    if report.get("source_manifest") != _quality_source_manifest(_account_plan_jobs(plan_id, user["id"])):
        report["stale"] = True
    else:
        report["stale"] = False
    return report


@router.post("/pipeline/plans/{plan_id}/director-cuts", status_code=201)
def create_director_cuts(plan_id: str, data: DirectorCutRequest, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _approved_release_manifest(plan_id, user["id"], jobs)
    if _supabase_platform_data_enabled():
        director_row = _latest_plan_artifact(user["id"], plan_id, "director_review")
        director = dict(director_row["payload"]) if director_row and director_row["status"] == "approved" else None
        audio_rows = _audio_asset_rows(user["id"], plan_id, {"dialogue"})
        music_rows = _audio_asset_rows(user["id"], plan_id, {"music", "sfx", "ambience"})
    else:
        with db() as c:
            director_row = c.execute("SELECT report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? AND status='approved' ORDER BY created_at DESC LIMIT 1",
                                     (user["id"], plan_id)).fetchone()
            voice_rows = c.execute("SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue' ORDER BY created_at",
                                   (user["id"], plan_id)).fetchall()
            music_rows = c.execute("SELECT kind,asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind IN ('music','sfx','ambience') ORDER BY created_at",
                                   (user["id"], plan_id)).fetchall()
        director = json.loads(director_row["report_json"]) if director_row else None
        audio_rows = [{"payload": json.loads(row["asset_json"])} for row in voice_rows]
    if not director:
        raise HTTPException(409, "Approve a director review before generating alternative cuts.")
    try:
        voices = [row["payload"] for row in audio_rows] if _supabase_platform_data_enabled() else [row["payload"] for row in audio_rows]
        music = ([{**row["payload"], "kind": row["kind"]} for row in music_rows] if _supabase_platform_data_enabled()
                 else [{**json.loads(row["asset_json"]), "kind": row["kind"]} for row in music_rows])
        base = build_plan_edl(plan_id, jobs, data.title, voices, music)
        versions = build_director_cut_versions(base, director)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    now = time.time()
    response = []
    for version in versions:
        version["source_manifest"] = manifest
        version["plan_id"] = plan_id
        if _supabase_platform_data_enabled():
            _save_plan_record(user["id"], plan_id, "director_cut_version", version["version_id"], version, "saved", now)
        else:
            with db() as c:
                c.execute("INSERT INTO plan_director_cuts(id,user_id,plan_id,version_id,cut_json,source_manifest,created_at) VALUES(?,?,?,?,?,?,?) "
                          "ON CONFLICT(user_id,plan_id,version_id) DO UPDATE SET id=excluded.id,cut_json=excluded.cut_json,source_manifest=excluded.source_manifest,created_at=excluded.created_at",
                          (uuid.uuid4().hex, user["id"], plan_id, version["version_id"], json.dumps(version), manifest, now))
        response.append({k: v for k, v in version.items() if k != "edl"})
    return {"plan_id": plan_id, "versions": response,
            "note": "Three separate editable EDL versions were saved. The original cut remains unchanged; render a version to preview it."}


@router.get("/pipeline/plans/{plan_id}/director-cuts")
def list_director_cuts(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _quality_source_manifest(jobs)
    if _supabase_platform_data_enabled():
        rows = _list_plan_records(user["id"], plan_id, "director_cut_version")
        versions = []
        for row in rows:
            item = dict(row["payload"])
            item["stale"] = item.get("source_manifest") != manifest
            versions.append({k: v for k, v in item.items() if k != "edl"})
    else:
        with db() as c:
            rows = c.execute("SELECT version_id,cut_json,source_manifest FROM plan_director_cuts WHERE user_id=? AND plan_id=? ORDER BY created_at,version_id",
                             (user["id"], plan_id)).fetchall()
        versions = []
        for row in rows:
            item = json.loads(row["cut_json"])
            item["stale"] = row["source_manifest"] != manifest
            versions.append({k: v for k, v in item.items() if k != "edl"})
    return {"plan_id": plan_id, "versions": versions}


@router.post("/pipeline/plans/{plan_id}/director-cuts/{version_id}/render", status_code=202)
def render_director_cut(plan_id: str, version_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _approved_release_manifest(plan_id, user["id"], jobs)
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], plan_id, "director_cut_version", version_id)
        version = dict(row["payload"]) if row else None
        source_manifest = version.get("source_manifest") if version else None
    else:
        with db() as c:
            row = c.execute("SELECT cut_json,source_manifest FROM plan_director_cuts WHERE user_id=? AND plan_id=? AND version_id=?",
                            (user["id"], plan_id, version_id)).fetchone()
        version = json.loads(row["cut_json"]) if row else None
        source_manifest = row["source_manifest"] if row else None
    if not row:
        raise HTTPException(404, "Director cut version not found.")
    if source_manifest != manifest:
        raise HTTPException(409, "This cut was built from different source footage. Generate fresh alternatives.")
    edl = version["edl"]
    try:
        render_job = submit_render(edl, edl.get("title", version.get("name", "Hifield Film")),
                                   int(edl.get("width", 1920)), int(edl.get("height", 1080)), int(edl.get("fps", 24)), owner_id=user["id"])
    except RenderError as exc:
        raise HTTPException(422, str(exc)) from exc
    record_id = uuid.uuid4().hex
    with db() as c:
        c.execute("INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                  (record_id, user["id"], "film_render",
                   json.dumps({"plan_id": plan_id, "render_job_id": render_job["job_id"], "director_cut": version_id}),
                   "queued", time.time(), time.time()))
    return {"plan_id": plan_id, "version_id": version_id, "render": render_job,
            "render_status_endpoint": "/api/v1/platform/pipeline/renders/" + render_job["job_id"]}


@router.post("/pipeline/plans/{plan_id}/assemble", status_code=202)
def assemble_production_plan(plan_id: str, data: PlanAssemblyRequest, user=Depends(current_user)):
    if data.voice_assets or data.music_assets:
        raise HTTPException(409, "Save dialogue, music and sound assets to the production plan first, then rerun and approve audio-visual synchronization.")
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    manifest = _quality_source_manifest(jobs)
    cloud = _supabase_platform_data_enabled()
    if cloud:
        director = _latest_plan_artifact(user["id"], plan_id, "director_review")
        continuity = _latest_plan_artifact(user["id"], plan_id, "continuity_review")
        quality = _latest_plan_artifact(user["id"], plan_id, "quality_review")
        sync_gate = _latest_record_row(user["id"], plan_id, "audio_visual_sync")
        director_report = dict(director["payload"]) if director else None
        continuity_report = dict(continuity["payload"]) if continuity else None
        quality_report = dict(quality["payload"]) if quality else None
        sync_payload = dict(sync_gate["payload"]) if sync_gate else None
        saved_voice = [row["payload"] for row in _audio_asset_rows(user["id"], plan_id, {"dialogue"})]
        saved_music = [{**row["payload"], "kind": row["kind"]}
                       for row in _audio_asset_rows(user["id"], plan_id, {"music", "sfx"})]
    else:
        with db() as c:
            director = c.execute("SELECT status,report_json FROM plan_director_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                 (user["id"], plan_id)).fetchone()
            continuity = c.execute("SELECT status,report_json FROM plan_continuity_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                   (user["id"], plan_id)).fetchone()
            quality = c.execute("SELECT status,report_json FROM plan_quality_reviews WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                (user["id"], plan_id)).fetchone()
            sync_gate = c.execute("SELECT status,source_manifest FROM plan_audio_visual_sync WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                                  (user["id"], plan_id)).fetchone()
            saved_rows = c.execute("SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='dialogue' ORDER BY created_at",
                                   (user["id"], plan_id)).fetchall()
            saved_music_rows = c.execute("SELECT kind,asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind IN ('music','sfx') ORDER BY created_at",
                                         (user["id"], plan_id)).fetchall()
        director_report = json.loads(director["report_json"]) if director else None
        continuity_report = json.loads(continuity["report_json"]) if continuity else None
        quality_report = json.loads(quality["report_json"]) if quality else None
        sync_payload = None
        saved_voice = [json.loads(row["asset_json"]) for row in saved_rows]
        saved_music = [{**json.loads(row["asset_json"]), "kind": row["kind"]} for row in saved_music_rows]
    for row, report, label in (
        (director, director_report, "A film-level director review"),
        (continuity, continuity_report, "A completed continuity scan"),
        (quality, quality_report, "A visual quality review"),
    ):
        status = row["status"] if row else None
        if not row or status != "approved":
            raise HTTPException(409, f"{label} and explicit human approval are required before film assembly.")
        if report.get("source_manifest") != manifest:
            raise HTTPException(409, f"{label} approval is stale or predates a shot change. Run a fresh review and approve it before assembly.")
    if not sync_gate or (sync_gate["status"] if cloud else sync_gate["status"]) != "approved":
        raise HTTPException(409, "A film-wide audio-visual synchronization review and explicit human approval are required before assembly.")
    if cloud:
        sync_report = (sync_payload or {}).get("report") or {}
        sync_manifest = (sync_payload or {}).get("source_manifest")
        sync_tolerance = sync_report.get("tolerance_seconds", 0.12)
    else:
        sync_manifest = sync_gate["source_manifest"]
        sync_tolerance = 0.12
    _, current_sync_manifest = _build_account_audio_visual_sync(plan_id, user["id"], sync_tolerance)
    if current_sync_manifest != sync_manifest:
        raise HTTPException(409, "Picture, audio or acting changed after synchronization approval. Run a fresh sync review and approve it before assembly.")
    try:
        edl = build_plan_edl(plan_id, jobs, data.title, saved_voice, saved_music,
                             data.width, data.height, data.fps)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    render_job = None
    if data.render:
        try:
            render_job = submit_render(edl, data.title, data.width, data.height, data.fps, owner_id=user["id"])
            with db() as c:
                c.execute("INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                          (uuid.uuid4().hex, user["id"], "film_render",
                           json.dumps({"plan_id": plan_id, "render_job_id": render_job["job_id"]}),
                           "queued", time.time(), time.time()))
        except RenderError as exc:
            raise HTTPException(422, str(exc)) from exc
    return {
        "plan_id": plan_id, "edl": edl, "render": render_job,
        "execution_state": "render_queued" if render_job else "edl_ready",
        "render_status_endpoint": ("/api/v1/platform/pipeline/renders/" + render_job["job_id"]) if render_job else None,
        "note": "Dialogue and sound assets are loaded from the account-owned production library. Continuity, quality, director and audio-visual synchronization approvals remain mandatory.",
    }


@router.post("/pipeline/plans/{plan_id}/dialogue", status_code=201)
def generate_plan_dialogue(plan_id: str, data: DialogueBatchRequest, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    from .audio import generate_speech, AudioProviderError
    from .providers import EngineConfigurationError
    generated = []
    for index, line in enumerate(data.lines):
        try:
            asset = generate_speech(line.text, line.voice, line.instructions, user["id"])
        except EngineConfigurationError as exc:
            raise HTTPException(503, str(exc)) from exc
        except AudioProviderError as exc:
            raise HTTPException(502, str(exc)) from exc
        duration = line.duration or asset.get("duration_seconds") or max(0.8, len(line.text.split()) / 2.5)
        saved = {
            "id": asset["id"], "url": asset["url"],
            "label": line.character + " — dialogue " + str(index + 1),
            "character": line.character, "text": line.text,
            "voice": line.voice, "start": line.start, "duration": duration,
            "volume": 100, "fade_in": 0, "fade_out": 0,
            "provider": asset.get("provider"), "model": asset.get("model"),
        }
        if _supabase_platform_data_enabled():
            _save_plan_record(user["id"], plan_id, "audio_asset", asset["id"], {**saved, "kind": "dialogue"}, "active")
        else:
            with db() as c:
                c.execute(
                    "INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                    (asset["id"], user["id"], plan_id, "dialogue", json.dumps(saved), time.time()),
                )
        generated.append(saved)
    return {
        "plan_id": plan_id, "generated": len(generated), "assets": generated,
        "note": "Speech is generated from the dialogue text supplied in this request. Timing uses measured MP3 duration when FFprobe is available, otherwise an estimate; review sync and lip movement.",
    }



@router.post("/pipeline/plans/{plan_id}/dialogue-corrections", status_code=201)
def create_plan_dialogue_correction(plan_id: str, data: DialogueCorrectionRequest, user=Depends(current_user)):
    """Generate a replacement voice take and audio-timed facial performance without mutating the active take."""
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    original = None
    if data.replaces_asset_id:
        if _supabase_platform_data_enabled():
            row = _get_audio_asset(user["id"], plan_id, data.replaces_asset_id, {"dialogue"})
            original = row["payload"] if row else None
        else:
            with db() as c:
                row = c.execute(
                    "SELECT asset_json FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue'",
                    (data.replaces_asset_id, user["id"], plan_id),
                ).fetchone()
            original = json.loads(row["asset_json"]) if row else None
        if not original:
            raise HTTPException(404, "The dialogue take to replace was not found or is no longer active.")
        if original.get("character") and original["character"].casefold() != data.character.casefold():
            raise HTTPException(409, "The replacement character must match the original dialogue take.")
    from .audio import generate_speech, AudioProviderError
    from .providers import EngineConfigurationError
    from .dialogue_correction import build_delivery_instructions, build_candidate_asset
    from .audio_alignment import build_audio_aligned_animation, AudioAlignmentError
    try:
        instructions = build_delivery_instructions(data.instructions, data.emotion, data.delivery)
        generated = generate_speech(data.text, data.voice, instructions, user["id"])
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except EngineConfigurationError as exc:
        raise HTTPException(503, str(exc)) from exc
    except AudioProviderError as exc:
        raise HTTPException(502, str(exc)) from exc
    alignment = None
    alignment_error = None
    try:
        alignment = build_audio_aligned_animation(
            plan_id, data.character, generated["url"], fps=24,
            emotion=data.emotion, delivery=data.delivery,
        )
    except (AudioAlignmentError, FileNotFoundError, ValueError) as exc:
        alignment_error = str(exc)[:600]
    measured_duration = (
        alignment.get("duration_seconds") if alignment else generated.get("duration_seconds")
    ) or (original or {}).get("duration") or max(0.8, len(data.text.split()) / 2.5)
    lip_sync = {
        "status": "aligned" if alignment else "unavailable",
        "animation_id": alignment.get("animation_id") if alignment else None,
        "duration_seconds": measured_duration,
        "fps": alignment.get("fps") if alignment else 24,
        "keyframe_count": alignment.get("keyframe_count", 0) if alignment else 0,
        "aligned_word_count": len(alignment.get("aligned_words", [])) if alignment else 0,
        "timing_method": alignment.get("timing_method") if alignment else None,
        "error": alignment_error,
    }
    candidate = build_candidate_asset(
        generated, character=data.character, text=data.text, voice=data.voice,
        start=data.start if data.start is not None else (original or {}).get("start", 0),
        duration=measured_duration, replaces_asset_id=data.replaces_asset_id,
        emotion=data.emotion, delivery=data.delivery, lip_sync=lip_sync,
    )
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "audio_asset", candidate["id"],
                          {**candidate, "kind": "dialogue_candidate"}, "pending")
        if alignment:
            _save_plan_record(user["id"], plan_id, "dialogue_animation", candidate["id"], alignment, "aligned")
    else:
        with db() as c:
            c.execute(
                "INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                (candidate["id"], user["id"], plan_id, "dialogue_candidate", json.dumps(candidate), time.time()),
            )
            if alignment:
                c.execute(
                    "INSERT INTO plan_dialogue_animations(id,user_id,plan_id,animation_json,created_at) VALUES(?,?,?,?,?)",
                    (candidate["id"], user["id"], plan_id, json.dumps(alignment), time.time()),
                )
    return {
        "plan_id": plan_id, "candidate": candidate,
        "lip_sync": lip_sync,
        "original_take_retained": bool(original),
        "approval_required": True,
        "note": "The new voice take is saved as a pending candidate. The active dialogue is unchanged until explicit approval. Word boundaries are audio-timed; intra-word visemes remain estimated.",
    }



@router.post("/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting", status_code=201)
def create_plan_dialogue_acting(plan_id: str, candidate_id: str, data: ActingPerformanceRequest, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _get_audio_asset(user["id"], plan_id, candidate_id, {"dialogue", "dialogue_candidate"})
    else:
        with db() as c:
            row = c.execute(
                "SELECT kind,asset_json FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind IN ('dialogue','dialogue_candidate')",
                (candidate_id, user["id"], plan_id),
            ).fetchone()
    if not row:
        raise HTTPException(404, "Active or pending dialogue take was not found.")
    asset = row["payload"] if _supabase_platform_data_enabled() else json.loads(row["asset_json"])
    from .acting_engine import build_audio_driven_acting
    from .audio_alignment import AudioAlignmentError
    from .performance_director import PerformanceDirectorError
    try:
        acting = build_audio_driven_acting(
            plan_id, asset.get("character") or "Narrator", asset["url"],
            emotion=data.emotion or asset.get("emotion") or "neutral",
            delivery=data.delivery or asset.get("delivery") or "natural",
            fps=data.fps, performance_style=data.performance_style,
            acting_intensity=data.acting_intensity,
            emotion_beats=data.emotion_beats, character_profile=data.character_profile,
        )
    except (AudioAlignmentError, PerformanceDirectorError, FileNotFoundError, ValueError) as exc:
        raise HTTPException(422, str(exc)[:800]) from exc
    acting["dialogue_asset_id"] = candidate_id
    acting["dialogue_asset_status"] = row["kind"]
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "dialogue_acting", acting["acting_id"], acting, "saved")
    else:
        with db() as c:
            c.execute(
                "INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                (acting["acting_id"], user["id"], plan_id, json.dumps(acting), time.time()),
            )
    return {"plan_id": plan_id, "acting_id": acting["acting_id"],
            "character_name": acting["character_name"], "duration_seconds": acting["duration_seconds"],
            "fps": acting["fps"], "keyframe_count": acting["keyframe_count"],
            "aligned_word_count": len(acting["aligned_words"]),
            "phoneme_count": acting.get("phoneme_timeline", {}).get("phoneme_count", 0),
            "phoneme_method": acting.get("phoneme_timeline", {}).get("method", "unavailable"),
            "emotion_beats": len(acting.get("facial_performance", {}).get("beats", [])),
            "facial_reconstruction": acting.get("facial_reconstruction_summary", {}),
            "facial_acting_intelligence": acting.get("facial_acting_intelligence", {}).get("summary", {}),
            "full_body_acting": acting.get("full_body_acting_intelligence", {}).get("summary", {}),
            "facial_performance_id": acting.get("facial_performance", {}).get("performance_id"),
            "facial_channels": len(acting["channel_groups"]["facial"]),
            "body_gaze_channels": len(acting["channel_groups"]["body_and_gaze"]),
            "vocal_features": acting["vocal_features"], "performance_style": acting["performance_style"],
            "note": "Unified acting track saved. Download its JSON through the GET endpoint and import it into a compatible Hifield Blender rig. Review before rendering."}


@router.get("/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting")
def get_plan_dialogue_acting(plan_id: str, candidate_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        rows = _acting_rows(user["id"], plan_id)
        row = next((item for item in rows if item["id"] == candidate_id or
                    item["payload"].get("dialogue_asset_id") == candidate_id), None)
    else:
        with db() as c:
            row = c.execute(
                "SELECT acting_json FROM plan_dialogue_acting WHERE id=? AND user_id=? AND plan_id=?",
                (candidate_id, user["id"], plan_id),
            ).fetchone()
            if not row:
                rows = c.execute(
                    "SELECT acting_json FROM plan_dialogue_acting WHERE user_id=? AND plan_id=? ORDER BY created_at DESC",
                    (user["id"], plan_id),
                ).fetchall()
                row = next(
                    (item for item in rows
                     if json.loads(item["acting_json"]).get("dialogue_asset_id") == candidate_id),
                    None,
                )
    if not row:
        raise HTTPException(404, "No unified acting track was found for this dialogue take.")
    return row["payload"] if _supabase_platform_data_enabled() else json.loads(row["acting_json"])


@router.get("/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/lip-sync")
def get_plan_dialogue_lip_sync(plan_id: str, candidate_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _animation_row(user["id"], plan_id, candidate_id)
    else:
        with db() as c:
            row = c.execute(
                "SELECT animation_json FROM plan_dialogue_animations WHERE id=? AND user_id=? AND plan_id=?",
                (candidate_id, user["id"], plan_id),
            ).fetchone()
    if not row:
        raise HTTPException(404, "No audio-aligned facial animation is available for this take.")
    return row["payload"] if _supabase_platform_data_enabled() else json.loads(row["animation_json"])


@router.post("/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/approve")
def approve_plan_dialogue_correction(plan_id: str, candidate_id: str,
                                     data: DialogueCorrectionApproval, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        candidate_row = _get_audio_asset(user["id"], plan_id, candidate_id, {"dialogue_candidate"})
        candidate = candidate_row["payload"] if candidate_row else None
    else:
        with db() as c:
            candidate_row = c.execute(
                "SELECT asset_json FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue_candidate'",
                (candidate_id, user["id"], plan_id),
            ).fetchone()
        candidate = json.loads(candidate_row["asset_json"]) if candidate_row else None
    if not candidate:
        raise HTTPException(404, "Pending dialogue correction candidate was not found.")
    if candidate.get("lip_sync", {}).get("status") != "aligned" and not data.acknowledge_unsynced:
        raise HTTPException(409, "Lip-sync alignment is unavailable. Review the audio manually and explicitly acknowledge the unsynced take.")
    old_id = candidate.get("replaces_asset_id")
    candidate["status"] = "approved"
    candidate["approval_note"] = data.note
    candidate["approved_at"] = time.time()
    if cloud:
        old_payload = None
        if old_id:
            old_row = _get_audio_asset(user["id"], plan_id, old_id, {"dialogue"})
            if not old_row:
                raise HTTPException(409, "The original dialogue take is no longer active; refresh assets before approval.")
            old_payload = {**old_row["payload"], "kind": "dialogue_backup"}
        from . import supabase_platform_store as store
        if not store.approve_dialogue_candidate(
            user["id"], plan_id, candidate_id, {**candidate, "kind": "dialogue"},
            old_id, old_payload, time.time()
        ):
            raise HTTPException(409, "Dialogue approval changed; reload and retry.")
    else:
        with db() as c:
            if old_id:
                old_row = c.execute(
                    "SELECT id FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue'",
                    (old_id, user["id"], plan_id),
                ).fetchone()
                if not old_row:
                    raise HTTPException(409, "The original dialogue take is no longer active; refresh assets before approval.")
                c.execute(
                    "UPDATE plan_audio_assets SET kind='dialogue_backup' WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue'",
                    (old_id, user["id"], plan_id),
                )
            c.execute(
                "UPDATE plan_audio_assets SET kind='dialogue',asset_json=? WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue_candidate'",
                (json.dumps(candidate), candidate_id, user["id"], plan_id),
            )
    return {
        "plan_id": plan_id, "asset": candidate, "status": "approved",
        "original_backup_id": old_id,
        "note": "Approved dialogue is now active for the next film assembly. The original take remains stored as a backup. Reassemble the film to use the new voice take.",
    }


@router.post("/pipeline/plans/{plan_id}/music-assets", status_code=201)
def save_plan_music_assets(plan_id: str, data: PlanMusicAssetBatch, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    assets = []
    for item in data.assets:
        if not account_media_url_owned(item.url, user["id"]):
            raise HTTPException(404, "Music media is not available to this account.")
        asset = item.model_dump()
        asset["id"] = asset["id"] or uuid.uuid4().hex
        asset["volume"] = min(100, asset["volume"])
        assets.append(asset)
    if _supabase_platform_data_enabled():
        _replace_plan_records(user["id"], plan_id, "music_asset",
                              [{**asset, "kind": "music"} for asset in assets])
    else:
        with db() as c:
            c.execute("DELETE FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='music'", (user["id"], plan_id))
            for asset in assets:
                c.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                          (asset["id"], user["id"], plan_id, "music", json.dumps(asset), time.time()))
    return {"plan_id": plan_id, "saved": len(assets), "assets": assets}


@router.post("/pipeline/plans/{plan_id}/sfx-assets", status_code=201)
def save_plan_sfx_assets(plan_id: str, data: PlanMusicAssetBatch, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    assets = []
    for item in data.assets:
        if not account_media_url_owned(item.url, user["id"]):
            raise HTTPException(404, "Sound-effect media is not available to this account.")
        asset = item.model_dump()
        asset["id"] = asset["id"] or uuid.uuid4().hex
        asset["volume"] = min(100, asset["volume"])
        assets.append(asset)
    if _supabase_platform_data_enabled():
        _replace_plan_records(user["id"], plan_id, "sfx_asset",
                              [{**asset, "kind": "sfx"} for asset in assets])
    else:
        with db() as c:
            c.execute("DELETE FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='sfx'",
                      (user["id"], plan_id))
            for asset in assets:
                c.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                          (asset["id"], user["id"], plan_id, "sfx", json.dumps(asset), time.time()))
    return {"plan_id": plan_id, "saved": len(assets), "assets": assets}


@router.get("/pipeline/plans/{plan_id}/audio-assets")
def list_plan_audio_assets(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        assets = [{**row["payload"], "kind": row["kind"]} for row in _audio_asset_rows(user["id"], plan_id)]
    else:
        with db() as c:
            rows = c.execute(
                "SELECT kind,asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? ORDER BY created_at",
                (user["id"], plan_id),
            ).fetchall()
        assets = [{**json.loads(row["asset_json"]), "kind": row["kind"]} for row in rows]
    for asset in assets:
        if str(asset.get("url", "")).startswith("supabase-object://"):
            from .supabase_storage import create_signed_download_url_for_key
            key = asset["url"][len("supabase-object://"):]
            asset["storage_ref"] = asset["url"]
            asset["url"] = create_signed_download_url_for_key(key, expires_in=300)
    return {"plan_id": plan_id, "assets": assets}



def _audio_visual_sync_manifest(jobs, audio_rows, acting_rows):
    audio_rows = [row for row in audio_rows if row["kind"] in {"dialogue", "music", "sfx", "ambience"}]
    source = {
        "shots": [{"id": row.get("id"), "status": row.get("status"), "payload": row.get("payload"), "result": row.get("result")} for row in jobs],
        "audio": [{"id": row["id"], "kind": row["kind"], "asset_json": row["asset_json"], "created_at": row["created_at"]} for row in audio_rows],
        "acting": [{"id": row["id"], "acting_json": row["acting_json"], "created_at": row["created_at"]} for row in acting_rows],
    }
    return hashlib.sha256(json.dumps(source, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def _build_account_audio_visual_sync(plan_id, user_id, tolerance):
    jobs = _account_plan_jobs(plan_id, user_id)
    if not jobs: raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        audio_rows = _audio_asset_rows(user_id, plan_id)
        acting_rows = _acting_rows(user_id, plan_id)
    else:
        with db() as c:
            audio_rows = c.execute("SELECT id,kind,asset_json,created_at FROM plan_audio_assets WHERE user_id=? AND plan_id=? ORDER BY created_at", (user_id, plan_id)).fetchall()
            acting_rows = c.execute("SELECT id,acting_json,created_at FROM plan_dialogue_acting WHERE user_id=? AND plan_id=? ORDER BY created_at", (user_id, plan_id)).fetchall()
    assets = [{**row["payload"], "id": row["id"], "kind": row["kind"]} if _supabase_platform_data_enabled()
              else {**json.loads(row["asset_json"]), "id": row["id"], "kind": row["kind"]} for row in audio_rows
              if row["kind"] in {"dialogue", "music", "sfx", "ambience"}]
    acting = [row["payload"] for row in acting_rows] if _supabase_platform_data_enabled() else [json.loads(row["acting_json"]) for row in acting_rows]
    try: report = build_audio_visual_sync_report(plan_id, jobs, assets, acting, tolerance)
    except ValueError as exc: raise HTTPException(422, str(exc)) from exc
    return report, _audio_visual_sync_manifest(jobs, audio_rows, acting_rows)


@router.post("/pipeline/plans/{plan_id}/shots/{shot_id}/visual-lip-sync")
def verify_visual_lip_sync(plan_id: str, shot_id: str, data: VisualLipSyncRequest, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    shot_job = next((row for row in jobs if (row.get("payload") or {}).get("plan_id") == plan_id
                     and str(((row.get("payload") or {}).get("shot") or {}).get("shot_id")) == shot_id
                     and row.get("status") == "succeeded" and (row.get("result") or {}).get("video_url")), None)
    if not shot_job:
        raise HTTPException(404, "Completed shot footage was not found for this plan.")
    cloud = _supabase_platform_data_enabled()
    if cloud:
        asset_row = _get_audio_asset(user["id"], plan_id, data.dialogue_asset_id, {"dialogue"})
        asset = asset_row["payload"] if asset_row else None
        acting_rows = _acting_rows(user["id"], plan_id)
        acting = next((row["payload"] for row in acting_rows
                       if row["payload"].get("dialogue_asset_id") == data.dialogue_asset_id), None)
        animation = _animation_row(user["id"], plan_id, data.dialogue_asset_id)
    else:
        with db() as conn:
            asset_row = conn.execute("SELECT asset_json FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue'",
                                     (data.dialogue_asset_id, user["id"], plan_id)).fetchone()
            acting_rows = conn.execute("SELECT acting_json FROM plan_dialogue_acting WHERE user_id=? AND plan_id=? ORDER BY created_at DESC",
                                       (user["id"], plan_id)).fetchall()
            animation = conn.execute("SELECT animation_json FROM plan_dialogue_animations WHERE id=? AND user_id=? AND plan_id=?",
                                     (data.dialogue_asset_id, user["id"], plan_id)).fetchone()
        asset = json.loads(asset_row["asset_json"]) if asset_row else None
        acting = next((json.loads(row["acting_json"]) for row in acting_rows
                       if json.loads(row["acting_json"]).get("dialogue_asset_id") == data.dialogue_asset_id), None)
    if not asset:
        raise HTTPException(404, "Active dialogue audio asset was not found for this account.")
    words = (acting or {}).get("aligned_words") or []
    if not words and animation:
        words = (animation["payload"] if cloud else json.loads(animation["animation_json"])).get("aligned_words", [])
    if not words:
        raise HTTPException(409, "No audio-timed word boundaries exist for this dialogue. Generate audio alignment first.")
    try:
        timeline, _ = _build_account_audio_visual_sync(plan_id, user["id"], data.tolerance_seconds)
        shot_timing = next((item for item in timeline.get("shot_timeline", []) if item.get("shot_id") == shot_id), None)
        audio_timing = next((item for item in timeline.get("audio_timeline", []) if item.get("asset_id") == data.dialogue_asset_id), None)
        if not shot_timing or not audio_timing:
            raise HTTPException(409, "Could not map this dialogue asset to the selected shot timeline.")
        offset = float(audio_timing.get("start_seconds", 0)) - float(shot_timing.get("start_seconds", 0))
        local_words = [{"word": item.get("word", ""), "start": float(item.get("start", 0)) + offset,
                        "end": float(item.get("end", 0)) + offset} for item in words]
        local_words = [item for item in local_words if item["end"] > 0 and item["start"] < float(shot_timing.get("duration_seconds", 0))]
        local_words = [{**item, "start": max(0.0, item["start"]),
                        "end": min(float(shot_timing.get("duration_seconds", 0)), item["end"])} for item in local_words]
        if not local_words:
            raise HTTPException(409, "The selected dialogue does not overlap the selected shot.")
        report = analyze_lip_sync_video((shot_job.get("result") or {})["video_url"], shot_id, local_words,
            sample_fps=data.sample_fps, tolerance_seconds=data.tolerance_seconds, character_name=asset.get("character"))
    except HTTPException:
        raise
    except (RuntimeError, ValueError, OSError) as exc:
        raise HTTPException(422, str(exc)) from exc
    report.update({"dialogue_asset_id": data.dialogue_asset_id, "character": asset.get("character"),
                   "video_job_id": shot_job.get("id"), "acting_id": (acting or {}).get("acting_id"),
                   "audio_url": asset.get("url"), "aligned_words": local_words,
                   "note": "The current verifier compares mouth movement with word timing, but does not yet confirm which visible person is speaking."})
    report_id = uuid.uuid4().hex
    manifest_payload = {"video_job_id": shot_job.get("id"), "video_url": (shot_job.get("result") or {}).get("video_url"),
                        "dialogue_asset_id": data.dialogue_asset_id, "asset": asset,
                        "acting_id": report.get("acting_id")}
    source_manifest = hashlib.sha256(json.dumps(manifest_payload, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    report.update({"report_id": report_id, "source_manifest": source_manifest, "shot_id": shot_id})
    if cloud:
        _save_plan_record(user["id"], plan_id, "visual_lip_sync_report", report_id, report, "complete")
    else:
        with db() as conn:
            conn.execute("INSERT INTO plan_visual_lip_sync_reports(id,user_id,plan_id,shot_id,dialogue_asset_id,report_json,source_manifest,created_at) VALUES(?,?,?,?,?,?,?,?)",
                         (report_id,user["id"],plan_id,shot_id,data.dialogue_asset_id,json.dumps(report),source_manifest,time.time()))
    return report


@router.get("/pipeline/plans/{plan_id}/shots/{shot_id}/visual-lip-sync")
def get_visual_lip_sync_report(plan_id: str, shot_id: str, dialogue_asset_id: str,
                               user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        rows = _list_plan_records(user["id"], plan_id, "visual_lip_sync_report")
        row = next((item for item in reversed(rows)
                    if item["payload"].get("shot_id") == shot_id and
                    item["payload"].get("dialogue_asset_id") == dialogue_asset_id), None)
        report = dict(row["payload"]) if row else None
    else:
        with db() as conn:
            row = conn.execute("SELECT report_json FROM plan_visual_lip_sync_reports WHERE user_id=? AND plan_id=? AND shot_id=? AND dialogue_asset_id=? ORDER BY created_at DESC LIMIT 1",
                               (user["id"], plan_id, shot_id, dialogue_asset_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
    if not row:
        raise HTTPException(404, "No visual lip-sync report exists for this shot and dialogue.")
    try:
        _, _, _, _, current_manifest = _current_lip_sync_sources(
            plan_id, shot_id, dialogue_asset_id, user["id"])
        report["stale"] = current_manifest != report.get("source_manifest")
    except HTTPException:
        report["stale"] = True
    return report


def _current_lip_sync_sources(plan_id: str, shot_id: str, dialogue_asset_id: str, user_id: str):
    jobs = _account_plan_jobs(plan_id, user_id)
    shot_job = next((row for row in jobs if (row.get("payload") or {}).get("plan_id") == plan_id
                     and str(((row.get("payload") or {}).get("shot") or {}).get("shot_id")) == shot_id
                     and row.get("status") == "succeeded" and (row.get("result") or {}).get("video_url")), None)
    if not shot_job:
        raise HTTPException(409, "The completed source shot is no longer available.")
    if _supabase_platform_data_enabled():
        asset_row = _get_audio_asset(user_id, plan_id, dialogue_asset_id, {"dialogue"})
        asset = asset_row["payload"] if asset_row else None
        acting_rows = _acting_rows(user_id, plan_id)
        acting_row = next((row for row in acting_rows if row["payload"].get("dialogue_asset_id") == dialogue_asset_id), None)
        acting_track = acting_row["payload"] if acting_row else None
        acting_row_id = acting_row["id"] if acting_row else None
    else:
        with db() as conn:
            asset_row = conn.execute("SELECT asset_json FROM plan_audio_assets WHERE id=? AND user_id=? AND plan_id=? AND kind='dialogue'",
                                     (dialogue_asset_id,user_id,plan_id)).fetchone()
            acting_rows = conn.execute("SELECT id,acting_json FROM plan_dialogue_acting WHERE user_id=? AND plan_id=? ORDER BY created_at DESC",
                                       (user_id,plan_id)).fetchall()
        asset = json.loads(asset_row["asset_json"]) if asset_row else None
        acting_row = next((row for row in acting_rows if json.loads(row["acting_json"]).get("dialogue_asset_id")==dialogue_asset_id),None)
        acting_track = json.loads(acting_row["acting_json"]) if acting_row else None
        acting_row_id = acting_row["id"] if acting_row else None
    if not asset:
        raise HTTPException(409, "The source dialogue asset is no longer active.")
    if not acting_row:
        raise HTTPException(409, "No saved acting track is available for this dialogue take.")
    manifest_payload = {"video_job_id":shot_job.get("id"),"video_url":(shot_job.get("result") or {}).get("video_url"),
                        "dialogue_asset_id":dialogue_asset_id,"asset":asset,"acting_id":acting_track.get("acting_id")}
    manifest = hashlib.sha256(json.dumps(manifest_payload,sort_keys=True,separators=(",", ":")).encode()).hexdigest()
    return shot_job,asset,acting_row_id,acting_track,manifest


@router.post("/pipeline/plans/{plan_id}/shots/{shot_id}/visual-lip-sync/correction", status_code=201)
def create_visual_lip_sync_correction(plan_id: str, shot_id: str, data: LipSyncCorrectionRequest, user=Depends(current_user)):
    cloud = _supabase_platform_data_enabled()
    if cloud:
        reports = _list_plan_records(user["id"], plan_id, "visual_lip_sync_report")
        row = next((item for item in reversed(reports)
                    if item["payload"].get("shot_id") == shot_id and
                    item["payload"].get("dialogue_asset_id") == data.dialogue_asset_id), None)
        report = row["payload"] if row else None
        report_id = row["id"] if row else None
        report_manifest = report.get("source_manifest") if report else None
    else:
        with db() as conn:
            row=conn.execute("SELECT id,report_json,source_manifest FROM plan_visual_lip_sync_reports WHERE user_id=? AND plan_id=? AND shot_id=? AND dialogue_asset_id=? ORDER BY created_at DESC LIMIT 1",
                             (user["id"],plan_id,shot_id,data.dialogue_asset_id)).fetchone()
        report = json.loads(row["report_json"]) if row else None
        report_id = row["id"] if row else None
        report_manifest = row["source_manifest"] if row else None
    if not row: raise HTTPException(404,"Run visual lip-sync verification for this shot and dialogue first.")
    shot_job,asset,acting_row_id,acting_track,manifest=_current_lip_sync_sources(plan_id,shot_id,data.dialogue_asset_id,user["id"])
    if manifest!=report_manifest: raise HTTPException(409,"The lip-sync report is stale. Verify the current shot and dialogue again.")
    if report.get("acting_id")!=acting_track.get("acting_id"): raise HTTPException(409,"The acting track changed after verification. Run visual lip-sync again.")
    try: correction=build_lip_sync_correction_plan(report,acting_track,data.manual_offset_seconds)
    except ValueError as exc: raise HTTPException(422,str(exc)) from exc
    correction["report_id"]=report_id; correction["source_manifest"]=manifest; correction["source_acting_row_id"]=acting_row_id
    if cloud:
        _save_plan_record(user["id"], plan_id, "visual_lip_sync_correction", correction["correction_id"],
                          {**correction, "shot_id": shot_id, "dialogue_asset_id": data.dialogue_asset_id},
                          "awaiting_human_approval")
    else:
        with db() as conn:
            conn.execute("INSERT INTO plan_visual_lip_sync_corrections(id,user_id,plan_id,shot_id,dialogue_asset_id,correction_json,source_manifest,status,created_at) VALUES(?,?,?,?,?,?,?,?,?)",
                         (correction["correction_id"],user["id"],plan_id,shot_id,data.dialogue_asset_id,json.dumps(correction),manifest,"awaiting_human_approval",time.time()))
    return correction


@router.get("/pipeline/plans/{plan_id}/visual-lip-sync/corrections/{correction_id}")
def get_visual_lip_sync_correction(plan_id: str, correction_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], plan_id, "visual_lip_sync_correction", correction_id)
        result = dict(row["payload"]) if row else None
        status = row["status"] if row else None
    else:
        with db() as conn:
            row=conn.execute("SELECT correction_json,status FROM plan_visual_lip_sync_corrections WHERE id=? AND user_id=? AND plan_id=?",
                             (correction_id,user["id"],plan_id)).fetchone()
        result=json.loads(row["correction_json"]) if row else None
        status=row["status"] if row else None
    if not row: raise HTTPException(404,"Lip-sync correction candidate was not found.")
    result["approval_status"]=status
    return result


@router.post("/pipeline/plans/{plan_id}/visual-lip-sync/corrections/{correction_id}/approve")
def approve_visual_lip_sync_correction(plan_id: str, correction_id: str, data: LipSyncCorrectionApproval, user=Depends(current_user)):
    cloud = _supabase_platform_data_enabled()
    if cloud:
        row = _get_plan_record(user["id"], plan_id, "visual_lip_sync_correction", correction_id)
        correction = dict(row["payload"]) if row else None
        status = row["status"] if row else None
        shot_id = correction.get("shot_id") if correction else None
        dialogue_asset_id = correction.get("dialogue_asset_id") if correction else None
        source_manifest = correction.get("source_manifest") if correction else None
    else:
        with db() as conn:
            row=conn.execute("SELECT shot_id,dialogue_asset_id,correction_json,source_manifest,status FROM plan_visual_lip_sync_corrections WHERE id=? AND user_id=? AND plan_id=?",
                             (correction_id,user["id"],plan_id)).fetchone()
        correction=json.loads(row["correction_json"]) if row else None
        status=row["status"] if row else None
        shot_id=row["shot_id"] if row else None
        dialogue_asset_id=row["dialogue_asset_id"] if row else None
        source_manifest=row["source_manifest"] if row else None
    if not row: raise HTTPException(404,"Lip-sync correction candidate was not found.")
    if status!="awaiting_human_approval": raise HTTPException(409,"This lip-sync correction has already been reviewed.")
    shot_job,asset,acting_row_id,acting_track,manifest=_current_lip_sync_sources(plan_id,shot_id,dialogue_asset_id,user["id"])
    if manifest!=source_manifest: raise HTTPException(409,"The correction is stale because its source shot, dialogue or acting track changed.")
    candidate=correction.get("preview_acting_track")
    if not candidate or not candidate.get("retiming",{}).get("human_confirmed_offset"):
        raise HTTPException(409,"Confirm a retiming offset and generate a preview before approval.")
    candidate["dialogue_asset_id"]=dialogue_asset_id; candidate["correction_id"]=correction_id
    candidate["correction_parent_id"]=acting_track.get("acting_id"); candidate["approval_note"]=data.note
    candidate["source_video_job_id"]=shot_job.get("id")
    if cloud:
        _save_plan_record(user["id"], plan_id, "dialogue_acting", candidate["acting_id"], candidate, "saved")
        if not _update_plan_artifact(user["id"], plan_id, "visual_lip_sync_correction", correction_id,
                                     correction, "approved", time.time()):
            raise HTTPException(409, "Lip-sync correction changed; reload and retry.")
    else:
        with db() as conn:
            conn.execute("INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                         (candidate["acting_id"],user["id"],plan_id,json.dumps(candidate),time.time()))
            conn.execute("UPDATE plan_visual_lip_sync_corrections SET status='approved',approved_at=?,approval_note=? WHERE id=? AND user_id=?",
                         (time.time(),data.note,correction_id,user["id"]))
    return {"plan_id":plan_id,"correction_id":correction_id,"status":"approved","acting_track":candidate,
            "note":"A new corrected acting-track version was saved. The original track and source footage remain available; rerun lip-sync and film-wide synchronization reviews."}


@router.post("/pipeline/plans/{plan_id}/audio-visual-sync", status_code=201)
def create_audio_visual_sync_review(plan_id: str, data: AudioVisualSyncRequest, user=Depends(current_user)):
    report, manifest = _build_account_audio_visual_sync(plan_id, user["id"], data.tolerance_seconds)
    review_id = uuid.uuid4().hex
    report["review_id"] = review_id
    report["source_manifest"] = manifest
    report["review_status"] = "awaiting_human_approval"
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "audio_visual_sync", review_id,
                          {"report": report, "source_manifest": manifest, "approval_note": None},
                          "awaiting_human_approval")
    else:
        with db() as c:
            c.execute("INSERT INTO plan_audio_visual_sync(id,user_id,plan_id,report_json,source_manifest,created_at,status) VALUES(?,?,?,?,?,?,?)", (review_id,user["id"],plan_id,json.dumps(report),manifest,time.time(),"awaiting_human_approval"))
    return report


@router.get("/pipeline/plans/{plan_id}/audio-visual-sync")
def get_audio_visual_sync_review(plan_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_record_row(user["id"], plan_id, "audio_visual_sync")
        if row:
            payload = row["payload"]
            report = dict(payload.get("report") or {})
            source_manifest, status, approval_note = payload.get("source_manifest"), row["status"], payload.get("approval_note")
    else:
        with db() as c:
            row = c.execute("SELECT report_json,source_manifest,status,approval_note FROM plan_audio_visual_sync WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],plan_id)).fetchone()
        if row:
            report = json.loads(row["report_json"])
            source_manifest, status, approval_note = row["source_manifest"], row["status"], row["approval_note"]
    if not row: raise HTTPException(404, "No audio-visual synchronization review exists for this plan.")
    _, current_manifest = _build_account_audio_visual_sync(plan_id,user["id"],report.get("tolerance_seconds",0.12))
    report["stale"] = current_manifest != source_manifest
    report["review_status"] = "stale" if report["stale"] else status
    report["approval_note"] = approval_note
    if report["stale"]: report["status"] = "stale"
    return report


@router.post("/pipeline/plans/{plan_id}/audio-visual-sync/approve")
def approve_audio_visual_sync_review(plan_id: str, data: AudioVisualSyncApproval, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _latest_record_row(user["id"], plan_id, "audio_visual_sync")
        if row:
            payload = dict(row["payload"])
            report = dict(payload.get("report") or {})
            source_manifest = payload.get("source_manifest")
    else:
        with db() as c:
            row = c.execute("SELECT id,report_json,source_manifest,status FROM plan_audio_visual_sync WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1", (user["id"],plan_id)).fetchone()
        if row:
            report = json.loads(row["report_json"])
            source_manifest = row["source_manifest"]
    if not row: raise HTTPException(404, "No audio-visual synchronization review exists for this plan.")
    _, current_manifest = _build_account_audio_visual_sync(plan_id,user["id"],report.get("tolerance_seconds",0.12))
    if current_manifest != source_manifest: raise HTTPException(409, "Audio, acting or picture changed after this sync review. Run a fresh synchronization review.")
    warnings = report.get("summary",{}).get("issue_counts",{}).get("warning",0)
    if warnings and not data.acknowledge_flags: raise HTTPException(409, "Review and explicitly acknowledge synchronization warnings before approval.")
    if _supabase_platform_data_enabled():
        payload.update({"report": report, "approval_note": data.note})
        if not _update_plan_artifact(user["id"], plan_id, "audio_visual_sync", row["id"], payload, "approved", time.time()):
            raise HTTPException(409, "Synchronization review changed; reload and retry.")
    else:
        with db() as c:
            c.execute("UPDATE plan_audio_visual_sync SET status='approved',approved_by=?,approval_note=? WHERE id=? AND user_id=?", (user["id"],data.note,row["id"],user["id"]))
    return {"plan_id":plan_id,"review_id":row["id"],"status":"approved","approved_by":user["id"],"note":"Synchronization approval is bound to the exact picture, audio and acting source manifest."}


@router.post("/pipeline/plans/{plan_id}/audio-visual-sync/correction-plan")
def create_audio_visual_correction_plan(plan_id: str, user=Depends(current_user)):
    """Create reviewable timing fixes from the latest current sync report; never applies edits."""
    if _supabase_platform_data_enabled():
        row = _latest_record_row(user["id"], plan_id, "audio_visual_sync")
        report = dict((row or {}).get("payload", {}).get("report") or {})
        source_manifest = (row or {}).get("payload", {}).get("source_manifest")
        review_status = row.get("status") if row else None
    else:
        with db() as c:
            row = c.execute(
                "SELECT id,report_json,source_manifest,status FROM plan_audio_visual_sync "
                "WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
        report = json.loads(row["report_json"]) if row else None
        source_manifest = row["source_manifest"] if row else None
        review_status = row["status"] if row else None
    if not row:
        raise HTTPException(404, "Run an audio-visual synchronization review first.")
    _, current_manifest = _build_account_audio_visual_sync(
        plan_id, user["id"], report.get("tolerance_seconds", 0.12)
    )
    if current_manifest != source_manifest:
        raise HTTPException(409, "The synchronization report is stale. Run a fresh review before planning corrections.")
    report["review_id"] = row["id"]
    try:
        plan = build_sync_correction_plan(report)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    plan["source_manifest"] = source_manifest
    plan["source_review_status"] = review_status
    return plan


@router.get("/pipeline/renders/{render_job_id}")
def account_render_status(render_job_id: str, user=Depends(current_user)):
    with db() as c:
        records = c.execute(
            "SELECT payload FROM jobs WHERE user_id=? AND kind='film_render'",
            (user["id"],),
        ).fetchall()
    owned = any(
        json.loads(row["payload"] or "{}").get("render_job_id") == render_job_id
        for row in records
    )
    if not owned:
        raise HTTPException(404, "Render job not found for this account.")
    try:
        return get_render_status(render_job_id, user["id"])
    except FileNotFoundError as exc:
        raise HTTPException(404, "Render job is not available.") from exc




# Keep generative audio routes separate from speech synthesis and provider routing.
from .audio_platform import router as audio_generation_router
router.include_router(audio_generation_router)


@router.post("/characters/reconstruction/brief", status_code=201)
def create_character_reconstruction_brief(data: CharacterReconstructionRequest, user=Depends(current_user)):
    """Create a reference-grounded 3D reconstruction brief; does not generate a mesh."""
    for reference in data.references:
        image_url = str(reference.get("image_url") or reference.get("url") or "").strip()
        if image_url.startswith("/media/"):
            if not account_media_reference_allowed(image_url, user["id"]):
                raise HTTPException(404, "Reference media not found for this account.")
        elif not approved_character_reference_url(image_url):
            raise HTTPException(422, "Remote reference host is not approved. Configure HIFIELD_CHARACTER_REFERENCE_HOSTS with trusted HTTPS image hosts.")
    try:
        report = build_reconstruction_brief(
            data.character_name, data.references, data.identity_profile,
            target=data.target, style=data.style,
        )
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    report["brief_id"] = uuid.uuid4().hex
    report["capabilities"] = reconstruction_capabilities()
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_brief",
                          report["brief_id"], report, "saved")
    else:
        with db() as c:
            c.execute(
                "INSERT INTO character_reconstruction_briefs(id,user_id,report_json,created_at) VALUES(?,?,?,?)",
                (report["brief_id"], user["id"], json.dumps(report), time.time()),
            )
    return report


@router.get("/characters/reconstruction/briefs")
def list_character_reconstruction_briefs(user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        rows = _list_plan_records(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_brief")
        briefs = [row["payload"] for row in reversed(rows[-50:])]
    else:
        with db() as c:
            rows = c.execute(
                "SELECT report_json FROM character_reconstruction_briefs WHERE user_id=? ORDER BY created_at DESC LIMIT 50",
                (user["id"],),
            ).fetchall()
        briefs = [json.loads(row["report_json"]) for row in rows]
    return {"briefs": briefs}


@router.post("/characters/reconstruction/briefs/{brief_id}/generate", status_code=202)
def generate_character_3d(brief_id: str, data: CharacterGenerationRequest, user=Depends(current_user)):
    """Submit a billable Meshy image-to-3D task after explicit user action."""
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_brief", brief_id)
        brief = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT report_json FROM character_reconstruction_briefs WHERE id=? AND user_id=?",
                            (brief_id, user["id"])).fetchone()
        brief = json.loads(row["report_json"]) if row else None
    if not brief:
        raise HTTPException(404, "Character reconstruction brief not found.")
    refs = brief.get("references") or []
    if not refs:
        raise HTTPException(422, "The reconstruction brief has no reference images.")
    # Front view is first, followed by up to three additional distinct angles.
    ordered_refs = sorted(refs, key=lambda item: (0 if item.get("view") == "front" else 1, 0 if item.get("is_primary") else 1))
    selected_refs = ordered_refs[:4]
    image_urls = []
    for item in selected_refs:
        url = str(item.get("image_url") or "")
        if url.startswith("/media/"):
            if not account_media_reference_allowed(url, user["id"]):
                raise HTTPException(404, "Reference image is not available to this account.")
            if not settings.public_base_url.startswith("https://"):
                raise HTTPException(422, "Local reference images require HIFIELD_PUBLIC_BASE_URL to be a public HTTPS origin.")
            url = settings.public_base_url + url
        if not approved_character_reference_url(url):
            raise HTTPException(422, "Provider reference host is not approved. Configure HIFIELD_CHARACTER_REFERENCE_HOSTS.")
        image_urls.append(url)
    traits = brief.get("identity_locks") or {}
    trait_text = "; ".join(f"{key}: {value}" for key, value in list(traits.items())[:12])
    texture_prompt = f"{brief.get('character_name', 'Character')}; {brief.get('style', 'cinematic_stylized')}. Preserve the reference face, hairstyle, costume and palette. {trait_text}"[:800]
    use_multi = bool(data.multi_view and len(image_urls) >= 2)
    if use_multi and selected_refs[0].get("view") != "front":
        raise HTTPException(422, "Multi-view reconstruction requires a reference labeled front; add the front view first.")
    try:
        if use_multi:
            submitted = submit_multi_image_to_3d(image_urls, ai_model=data.ai_model or "meshy-7.5", texture_model=data.texture_model or "meshy-7", texture_prompt=texture_prompt)
        else:
            submitted = submit_image_to_3d(image_urls[0], ai_model=data.ai_model, texture_model=data.texture_model, pose_mode=data.pose_mode, texture_prompt=texture_prompt)
    except MeshyError as exc:
        raise HTTPException(502 if "HTTP" in str(exc) or "request failed" in str(exc) else 503, str(exc)) from exc
    generation_id = uuid.uuid4().hex
    result = {
        **submitted,
        "generation_id": generation_id,
        "brief_id": brief_id,
        "character_name": brief.get("character_name"),
        "status": submitted["status"],
        "asset_url": None,
        "thumbnail_url": None,
        "provider": "meshy",
        "generation_mode": submitted.get("generation_mode", "single_image"),
        "reference_image_count": len(image_urls) if use_multi else 1,
        "note": "Multi-view geometry is fused from supplied views when two or more references are available. Rigging is a separate, billable stage requiring explicit approval.",
    }
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_generation",
                          generation_id, result, result["status"], now)
    else:
        with db() as c:
            c.execute(
                "INSERT INTO character_reconstruction_generations(id,user_id,brief_id,provider_task_id,model,status,generation_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)",
                (generation_id, user["id"], brief_id, submitted["provider_task_id"], submitted["model"], submitted["status"], json.dumps(result), now, now),
            )
    return result


@router.post("/characters/reconstruction/generations/{generation_id}/rig", status_code=202)
def rig_character_generation(generation_id: str, data: CharacterRigRequest, user=Depends(current_user)):
    """Submit a separate billable humanoid rig task after the mesh has succeeded."""
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_generation", generation_id)
        source = dict(row["payload"]) if row else None
        existing_rows = _list_plan_records(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation")
        existing = next((item for item in reversed(existing_rows) if item["payload"].get("generation_id") == generation_id), None)
        provider_task_id = source.get("provider_task_id") if source else None
        generation_status = row["status"] if row else None
    else:
        with db() as c:
            row = c.execute("SELECT provider_task_id,status,generation_json FROM character_reconstruction_generations WHERE id=? AND user_id=?", (generation_id, user["id"])).fetchone()
            existing = c.execute("SELECT id,generation_json FROM character_rig_generations WHERE generation_id=? AND user_id=? ORDER BY created_at DESC LIMIT 1", (generation_id, user["id"])).fetchone()
        source = json.loads(row["generation_json"]) if row else None
        provider_task_id = row["provider_task_id"] if row else None
        generation_status = row["status"] if row else None
    if not row:
        raise HTTPException(404, "Character generation not found.")
    if generation_status != "succeeded" or not source.get("asset_url"):
        raise HTTPException(409, "Wait for a successful 3D mesh and saved GLB before rigging.")
    if existing:
        prior = existing["payload"] if _supabase_platform_data_enabled() else json.loads(existing["generation_json"])
        return {**prior, "status": "already_submitted", "note": "A rigging task already exists; no duplicate paid task was submitted."}
    try:
        submitted = submit_rigging(provider_task_id, height_meters=data.height_meters, skeleton_template=data.skeleton_template, include_fingers=data.include_fingers)
    except MeshyError as exc:
        raise HTTPException(502 if "HTTP" in str(exc) or "request failed" in str(exc) else 503, str(exc)) from exc
    rig_id = uuid.uuid4().hex
    result = {**submitted, "rigging_id": rig_id, "generation_id": generation_id, "character_name": source.get("character_name"), "rigged_asset_url": None, "walking_asset_url": None, "running_asset_url": None, "note": "Rigging submitted separately. The original unrigged GLB is retained."}
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation", rig_id, result, result["status"], now)
    else:
        with db() as c:
            c.execute("INSERT INTO character_rig_generations(id,user_id,generation_id,provider_task_id,status,generation_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)", (rig_id, user["id"], generation_id, submitted["provider_task_id"], submitted["status"], json.dumps(result), now, now))
    return result


@router.get("/characters/reconstruction/riggings/{rigging_id}")
def get_character_rigging(rigging_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation", rigging_id)
        result = dict(row["payload"]) if row else None
        provider_task_id = result.get("provider_task_id") if result else None
        generation_id = result.get("generation_id") if result else None
    else:
        with db() as c:
            row = c.execute("SELECT * FROM character_rig_generations WHERE id=? AND user_id=?", (rigging_id, user["id"])).fetchone()
        result = json.loads(row["generation_json"]) if row else None
        provider_task_id = row["provider_task_id"] if row else None
        generation_id = row["generation_id"] if row else None
    if not row:
        raise HTTPException(404, "Character rigging task not found.")
    if result.get("status") not in {"succeeded", "failed", "canceled"}:
        try:
            latest = get_rigging_task(provider_task_id)
            result.update(latest)
            result["rigging_id"] = rigging_id
            result["generation_id"] = generation_id
            if latest["status"] == "succeeded" and latest.get("rigged_glb_url") and not result.get("rigged_asset_url"):
                result["rigged_asset_url"] = download_generated_glb(latest["rigged_glb_url"], user["id"], "rig-" + rigging_id)
                result["rigged_persistent_asset"] = _persist_character_media(
                    user["id"], result["rigged_asset_url"], "rig-" + rigging_id + ".glb")
            if latest["status"] == "succeeded" and latest.get("walking_glb_url") and not result.get("walking_asset_url"):
                result["walking_asset_url"] = download_generated_glb(latest["walking_glb_url"], user["id"], "walk-" + rigging_id)
                result["walking_persistent_asset"] = _persist_character_media(
                    user["id"], result["walking_asset_url"], "walk-" + rigging_id + ".glb")
            if latest["status"] == "succeeded" and latest.get("running_glb_url") and not result.get("running_asset_url"):
                result["running_asset_url"] = download_generated_glb(latest["running_glb_url"], user["id"], "run-" + rigging_id)
                result["running_persistent_asset"] = _persist_character_media(
                    user["id"], result["running_asset_url"], "run-" + rigging_id + ".glb")
            if latest["status"] == "succeeded" and not result.get("usage_recorded"):
                credits = latest.get("consumed_credits")
                if credits is not None and float(credits) > 0:
                    record_usage_event(user["id"], "character_rigging", "meshy", "rigging-v2", float(credits), "provider_credits", {"rigging_id": rigging_id, "generation_id": generation_id})
                result["usage_recorded"] = True
        except MeshyError as exc:
            raise HTTPException(502, str(exc)) from exc
        if _supabase_platform_data_enabled():
            _update_plan_artifact(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation",
                                  rigging_id, result, result.get("status", "unknown"), time.time())
        else:
            with db() as c:
                c.execute("UPDATE character_rig_generations SET status=?,generation_json=?,updated_at=? WHERE id=? AND user_id=?", (result.get("status", "unknown"), json.dumps(result), time.time(), rigging_id, user["id"]))
    return result

@router.post("/characters/reconstruction/riggings/{rigging_id}/compatibility")
def inspect_character_rig_compatibility(rigging_id: str, user=Depends(current_user)):
    """Inspect a saved rigged GLB and return Hifield semantic bone mappings."""
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation", rigging_id)
        result = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT generation_json FROM character_rig_generations WHERE id=? AND user_id=?", (rigging_id, user["id"])).fetchone()
        result = json.loads(row["generation_json"]) if row else None
    if not row:
        raise HTTPException(404, "Character rigging task not found.")
    asset_url = result.get("rigged_asset_url")
    if not asset_url or not asset_url.startswith("/media/"):
        raise HTTPException(409, "Wait for the rigged GLB to be saved before compatibility inspection.")
    media_root = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
    relative = asset_url[len("/media/"):]
    asset_path = (media_root / relative).resolve()
    if media_root not in asset_path.parents or not asset_path.is_file() or asset_path.suffix.lower() != ".glb":
        raise HTTPException(404, "Saved rigged GLB could not be resolved.")
    try:
        report = inspect_glb_rig(asset_path.read_bytes())
    except (OSError, RigCompatibilityError) as exc:
        raise HTTPException(422, str(exc)) from exc
    report["rigging_id"] = rigging_id
    report["character_name"] = result.get("character_name")
    return report


@router.post("/characters/reconstruction/riggings/{rigging_id}/retarget")
def retarget_character_choreography(rigging_id: str, data: CharacterRetargetRequest, user=Depends(current_user)):
    """Map one Hifield choreography actor track to a saved provider humanoid rig."""
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_rig_generation", rigging_id)
        result = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute("SELECT generation_json FROM character_rig_generations WHERE id=? AND user_id=?", (rigging_id, user["id"])).fetchone()
        result = json.loads(row["generation_json"]) if row else None
    if not row:
        raise HTTPException(404, "Character rigging task not found.")
    asset_url = result.get("rigged_asset_url")
    if not asset_url or not asset_url.startswith("/media/"):
        raise HTTPException(409, "Wait for the rigged GLB to be saved before retargeting.")
    media_root = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
    asset_path = (media_root / asset_url[len("/media/"):]).resolve()
    if media_root not in asset_path.parents or not asset_path.is_file() or asset_path.suffix.lower() != ".glb":
        raise HTTPException(404, "Saved rigged GLB could not be resolved.")
    try:
        compatibility = inspect_glb_rig(asset_path.read_bytes())
        retargeted = retarget_choreography(data.choreography, compatibility, data.character_name or result.get("character_name"))
    except (OSError, RigCompatibilityError) as exc:
        raise HTTPException(422, str(exc)) from exc
    safe_user = "".join(ch for ch in str(user["id"]) if ch.isalnum() or ch in "-_")[:80] or "user"
    output_dir = media_root / "characters" / safe_user / "retargeted"
    output_dir.mkdir(parents=True, exist_ok=True)
    output_name = uuid.uuid4().hex + ".json"
    output_path = output_dir / output_name
    retargeted["rigging_id"] = rigging_id
    retargeted["compatibility_report"] = compatibility
    output_path.write_text(json.dumps(retargeted, ensure_ascii=False, indent=2), encoding="utf-8")
    retargeted["retarget_json_url"] = "/media/characters/" + safe_user + "/retargeted/" + output_name
    retargeted["blender_importer"] = "engine/tools/hifield_blender_retarget_glb.py"
    return retargeted


@router.get("/characters/reconstruction/generations/{generation_id}")
def get_character_3d_generation(generation_id: str, user=Depends(current_user)):
    if _supabase_platform_data_enabled():
        row = _get_plan_record(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_generation", generation_id)
        result = dict(row["payload"]) if row else None
        provider_task_id = result.get("provider_task_id") if result else None
        brief_id = result.get("brief_id") if result else None
        model = result.get("model") if result else None
    else:
        with db() as c:
            row = c.execute("SELECT * FROM character_reconstruction_generations WHERE id=? AND user_id=?",
                            (generation_id, user["id"])).fetchone()
        result = json.loads(row["generation_json"]) if row else None
        provider_task_id = row["provider_task_id"] if row else None
        brief_id = row["brief_id"] if row else None
        model = row["model"] if row else None
    if not row:
        raise HTTPException(404, "Character generation not found.")
    if result.get("status") not in {"succeeded", "failed", "canceled"}:
        try:
            latest = get_image_to_3d_task(provider_task_id)
            result.update(latest)
            result["generation_id"] = generation_id
            result["brief_id"] = brief_id
            result["character_name"] = result.get("character_name")
            if latest["status"] == "succeeded" and latest.get("model_url") and not result.get("asset_url"):
                result["asset_url"] = download_generated_glb(latest["model_url"], user["id"], generation_id)
                result["asset_downloaded"] = True
                result["persistent_asset"] = _persist_character_media(
                    user["id"], result["asset_url"], generation_id + ".glb")
            if latest["status"] == "succeeded" and not result.get("usage_recorded"):
                credits = latest.get("consumed_credits")
                if credits is not None and float(credits) > 0:
                    record_usage_event(user["id"], "character_3d_generation", "meshy", model, float(credits), "provider_credits", {"generation_id": generation_id, "brief_id": brief_id})
                result["usage_recorded"] = True
        except MeshyError as exc:
            raise HTTPException(502, str(exc)) from exc
        if _supabase_platform_data_enabled():
            _update_plan_artifact(user["id"], _CHARACTER_RECORD_SCOPE, "character_reconstruction_generation",
                                  generation_id, result, result.get("status", "unknown"), time.time())
        else:
            with db() as c:
                c.execute(
                    "UPDATE character_reconstruction_generations SET status=?,generation_json=?,updated_at=? WHERE id=? AND user_id=?",
                    (result.get("status", "unknown"), json.dumps(result), time.time(), generation_id, user["id"]),
                )
    return result


class ReactiveChoreographyRequest(BaseModel):
    choreography: dict = Field(...)
    reaction_events: list[dict] = Field(default_factory=list, max_length=100)
    actor_profiles: dict = Field(default_factory=dict)
    camera_shots: list[dict] = Field(default_factory=list, max_length=100)


@router.post("/pipeline/plans/{plan_id}/reactive-choreography", status_code=201)
def create_plan_reactive_choreography(plan_id: str, data: ReactiveChoreographyRequest, user=Depends(current_user)):
    """Create additive multi-actor attention and reaction cues for an owned plan."""
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        report = build_reactive_choreography(
            data.choreography, data.reaction_events, data.actor_profiles, data.camera_shots
        )
    except ReactiveChoreographyError as exc:
        raise HTTPException(422, str(exc)) from exc
    report["plan_id"] = plan_id
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_artifact(user["id"], plan_id, "reactive_choreography", report["reactive_id"], report, "complete", now)
    else:
        with db() as c:
            c.execute(
                "INSERT INTO plan_reactive_choreography(id,user_id,plan_id,report_json,created_at) VALUES(?,?,?,?,?)",
                (report["reactive_id"], user["id"], plan_id, json.dumps(report), now),
            )
    return report


@router.get("/pipeline/plans/{plan_id}/reactive-choreography")
def get_plan_reactive_choreography(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_plan_artifact(user["id"], plan_id, "reactive_choreography")
        report = dict(row["payload"]) if row else None
    else:
        with db() as c:
            row = c.execute(
                "SELECT report_json FROM plan_reactive_choreography WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
        report = json.loads(row["report_json"]) if row else None
    if not row: raise HTTPException(404, "No reactive choreography report exists for this plan.")
    return report


class ActorAnimationExportRequest(BaseModel):
    reactive_report: dict = Field(...)
    actor_tracks: dict = Field(...)
    rig_profiles: dict = Field(default_factory=dict)


@router.post("/pipeline/plans/{plan_id}/actor-animation-export", status_code=201)
def create_actor_animation_export(plan_id: str, data: ActorAnimationExportRequest, user=Depends(current_user)):
    """Persist a rig-aware actor animation package for an owned production plan."""
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        package = build_actor_animation_package(data.reactive_report, data.actor_tracks, data.rig_profiles)
    except ActorAnimationError as exc:
        raise HTTPException(422, str(exc)) from exc
    package["plan_id"] = plan_id
    export_id = uuid.uuid4().hex
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "actor_animation_export", export_id, package, "complete")
    else:
        with db() as c:
            c.execute(
                "INSERT INTO plan_actor_animation_exports(id,user_id,plan_id,package_json,created_at) VALUES(?,?,?,?,?)",
                (export_id, user["id"], plan_id, json.dumps(package), time.time()),
            )
    return package


@router.get("/pipeline/plans/{plan_id}/actor-animation-export")
def get_actor_animation_export(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        row = _latest_record_row(user["id"], plan_id, "actor_animation_export")
        package = row.get("payload") if row else None
    else:
        with db() as c:
            row = c.execute(
                "SELECT package_json FROM plan_actor_animation_exports WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
        package = json.loads(row["package_json"]) if row else None
    if not row:
        raise HTTPException(404, "No actor animation export exists for this plan.")
    return package


@router.get("/pipeline/plans/{plan_id}/release-readiness")
def get_plan_release_readiness(plan_id: str, user=Depends(current_user)):
    """Aggregate current production stages and mandatory release approvals."""
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    production = inspect_plan_jobs(plan_id, jobs)
    if _supabase_platform_data_enabled():
        from . import supabase_platform_store as store
        identity_refs = store.list_plan_artifacts(user["id"], plan_id, "identity_reference")
        latest = {}
        type_map = {
            "continuity":"continuity_review", "technical_quality":"quality_review",
            "director":"director_review", "semantic_film":"semantic_review",
            "story_intelligence":"story_intelligence", "script_verification":"script_verification",
        }
        for key, artifact_type in type_map.items():
            item = _latest_plan_artifact(user["id"], plan_id, artifact_type)
            latest[key] = ({"report_json":json.dumps(item["payload"]), "status":item["status"]}
                           if item else None)
        audio_rows = _audio_asset_rows(user["id"], plan_id)
        asset_counts = {}
        for item in audio_rows:
            asset_counts[item["kind"]] = asset_counts.get(item["kind"], 0) + 1
        sync = _latest_record_row(user["id"], plan_id, "audio_visual_sync")
        production["dialogue_assets"] = asset_counts.get("dialogue", 0)
        production["music_assets"] = asset_counts.get("music", 0)
        production["sfx_assets"] = asset_counts.get("sfx", 0)
        production["identity_references"] = len(identity_refs)
    else:
        with db() as conn:
            counts = conn.execute(
                "SELECT kind,COUNT(*) AS n FROM plan_audio_assets WHERE user_id=? AND plan_id=? GROUP BY kind",
                (user["id"], plan_id),
            ).fetchall()
            reference = conn.execute(
                "SELECT COUNT(*) AS n FROM plan_identity_refs WHERE user_id=? AND plan_id=?",
                (user["id"], plan_id),
            ).fetchone()
            latest = {}
            for key, table in (
                ("continuity", "plan_continuity_reviews"),
                ("technical_quality", "plan_quality_reviews"),
                ("director", "plan_director_reviews"),
                ("semantic_film", "plan_semantic_reviews"),
                ("story_intelligence", "plan_story_intelligence"),
                ("script_verification", "plan_script_verifications"),
            ):
                mandatory = key in {"continuity", "technical_quality", "director"}
                row = conn.execute(
                    f"SELECT report_json,status FROM {table} WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1"
                    if mandatory else
                    f"SELECT report_json,NULL AS status FROM {table} WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                    (user["id"], plan_id),
                ).fetchone()
                latest[key] = dict(row) if row else None
            sync = conn.execute(
                "SELECT status,source_manifest FROM plan_audio_visual_sync WHERE user_id=? AND plan_id=? ORDER BY created_at DESC LIMIT 1",
                (user["id"], plan_id),
            ).fetchone()
        asset_counts = {row["kind"]: int(row["n"]) for row in counts}
        production["dialogue_assets"] = asset_counts.get("dialogue", 0)
        production["music_assets"] = asset_counts.get("music", 0)
        production["sfx_assets"] = asset_counts.get("sfx", 0)
        production["identity_references"] = int(reference["n"] if reference else 0)
    manifest = _quality_source_manifest(jobs) if production.get("ready") else None
    reviews = {}
    for key in ("continuity", "technical_quality", "director"):
        row = latest.get(key)
        if row:
            report = json.loads(row["report_json"])
            reviews[key] = {"status": row["status"], "source_manifest": report.get("source_manifest")}
        else:
            reviews[key] = None
    if sync:
        try:
            sync_source_manifest = (sync.get("payload") or {}).get("source_manifest") if _supabase_platform_data_enabled() else sync["source_manifest"]
            sync_report = (sync.get("payload") or {}).get("report") or {} if _supabase_platform_data_enabled() else {}
            _, current_sync_manifest = _build_account_audio_visual_sync(
                plan_id, user["id"], sync_report.get("tolerance_seconds", 0.12) if _supabase_platform_data_enabled() else 0.12)
            sync_current = current_sync_manifest == sync_source_manifest
        except HTTPException:
            sync_current = False
        reviews["audio_visual_sync"] = {"status": sync["status"] if sync_current else "stale",
                                         "source_manifest": sync_source_manifest}
    else:
        reviews["audio_visual_sync"] = None
    for key in ("semantic_film", "story_intelligence", "script_verification"):
        row = latest.get(key)
        if row:
            report = json.loads(row["report_json"])
            reviews[key] = {"status": report.get("status", "complete"),
                            "source_manifest": report.get("source_manifest")}
        else:
            reviews[key] = None
    result = build_release_readiness(plan_id, production, reviews, manifest)
    result["workflow"] = {
        "next_action": (
            "generate_remaining_shots" if not production.get("ready") else
            "add_identity_references" if not production.get("identity_references") else
            "run_continuity_review" if not reviews["continuity"] or reviews["continuity"]["status"] != "approved" else
            "run_technical_quality_review" if not reviews["technical_quality"] or reviews["technical_quality"]["status"] != "approved" else
            "run_director_review" if not reviews["director"] or reviews["director"]["status"] != "approved" else
            "run_audio_visual_sync_review" if not reviews["audio_visual_sync"] or reviews["audio_visual_sync"]["status"] != "approved" else
            "assemble_and_render"
        ),
        "rendering_is_separate": True,
    }
    return result
