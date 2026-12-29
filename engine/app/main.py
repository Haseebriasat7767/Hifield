from fastapi import FastAPI, HTTPException, Request, UploadFile, File, Form
from fastapi.staticfiles import StaticFiles
from pathlib import Path
import json
import uuid
import time
import os
import tempfile
from collections import defaultdict, deque
from threading import Lock
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .platform_services import router as platform_router, init_platform, record_usage_event, current_user, account_media_url_owned
from .commercial_research import router as commercial_router, init_commercial
from .hifield_cloud_api import router as hifield_cloud_router
from .video_adapters import submit_kling_omni_repair
from .schemas import StoryPackageRequest, StudioTaskRequest, GenerationResult, ImageGenerationRequest
from .media import generate_image, MediaProviderError
from .video import submit_video_job, refresh_video_job, VideoProviderError
from .schemas import VideoGenerationRequest, VideoJobStatusRequest, SpeechGenerationRequest
from .audio import generate_speech, AudioProviderError
from .creative_engine import build_story_package
from .providers import EngineConfigurationError, ModelProviderError
from .workflows import run_studio_task
from .render import submit_render, get_render_status, retry_render, start_render_worker, stop_render_worker, RenderError
from .render_schemas import RenderRequest
from .projects import project_owned_by, initialize_projects, create_project, list_projects, get_project, update_project, delete_project, add_asset, list_assets, get_workspace, save_workspace, initialize_continuity, list_continuity_facts, create_continuity_fact, update_continuity_fact, delete_continuity_fact, continuity_context
from . import supabase_database
from .facial_animation import generate_facial_animation
from .audio_alignment import build_audio_aligned_animation, AudioAlignmentError
from .performance_director import build_character_performance_director, PerformanceDirectorError
from .action_blocking import generate_action_blocking
from .multi_choreography import build_choreography
from .interaction_engine import solve_interactions, InteractionEngineError
from .camera_director import build_camera_path, validate_camera_path, evaluate_camera_safety, build_safe_camera_path, CameraDirectorError
from .project_schemas import ProjectCreate, ProjectUpdate, ProjectAssetCreate, ContinuityFactCreate, ContinuityFactUpdate, VisualCompareRequest, VisualIdentityProfileCreate, VisualIdentityProfileUpdate, VisualIdentityCheckRequest, VideoContinuityScanRequest, ShotRepairRequest, ShotRepairEvaluationRequest, TemporalContinuityRequest, MotionTrackingRequest, CharacterPerformanceRequest, MotionRetargetRequest, Rig3DCreateRequest, CharacterMeshCreateRequest, CharacterConceptRequest, FacialAnimationRequest, AudioAlignedFacialAnimationRequest, CharacterPerformanceDirectorRequest, ActionBlockingRequest, MultiCharacterChoreographyRequest
from .visual_consistency import compare_visuals, VisualComparisonError
from .video_continuity import scan_video, VideoContinuityError, prepare_repair_references, evaluate_replacement_video
from .temporal_continuity import evaluate_temporal_continuity
from .motion_tracking import track_video_motion, list_motion_tracking_reports, MotionTrackingUnavailable
from .character_reidentification import reidentify_project_tracks
from .character_performance import analyze_character_performance, PerformanceEngineUnavailable
from .motion_retargeting import retarget_performance_report, MotionRetargetError
from .rigging_3d import create_humanoid_rig_manifest
from .visual_profiles import initialize_visual_profiles, list_visual_profiles, create_visual_profile, get_visual_profile, update_visual_profile, delete_visual_profile, save_visual_check, list_visual_checks, VisualProfileError, visual_identity_context, save_video_continuity_scan, list_video_continuity_scans, get_video_continuity_scan

app = FastAPI(
    title="Hifield Engine API",
    version="0.1.0",
    description="Hifield's provider-independent creative orchestration API."
)
MEDIA_PATH = Path(__file__).resolve().parent.parent / settings.media_dir
MEDIA_PATH.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(MEDIA_PATH)), name="media")
app.include_router(platform_router)

app.include_router(commercial_router)
app.include_router(hifield_cloud_router)


_RATE_BUCKETS = defaultdict(deque)
_RATE_LOCK = Lock()
_RATE_REDIS = None
_RATE_REDIS_ERROR = None
_PUBLIC_API_PATHS = {
    "/api/v1/platform/auth/register",
    "/api/v1/platform/auth/login",
    "/api/v1/platform/auth/refresh",
    "/api/v1/platform/billing/plans",
}
_WORKER_PATH_PREFIXES = (
    "/api/v1/platform/workers/claim",
)
_WORKER_PATH_MARKERS = ("/api/v1/platform/workers/",)
_WEBHOOK_PREFIX = "/api/v1/platform/billing/webhooks/"


async def _distributed_rate_limit_exceeded(identity: str, scope: str, limit: int) -> bool:
    """Use an atomic Redis sliding window when configured; fail closed on outage."""
    global _RATE_REDIS
    redis_url = os.getenv("HIFIELD_REDIS_URL", "").strip()
    if not redis_url:
        return False
    if _RATE_REDIS_ERROR or _RATE_REDIS is None:
        raise RuntimeError("Configured Redis rate limiter is unavailable.")
    key = f"hifield:ratelimit:{identity}:{scope}"
    script = (
        "redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ARGV[1]); "
        "local count = redis.call('ZCARD', KEYS[1]); "
        "if count >= tonumber(ARGV[2]) then return 0 end; "
        "redis.call('ZADD', KEYS[1], ARGV[3], ARGV[4]); "
        "redis.call('EXPIRE', KEYS[1], 120); return 1"
    )
    allowed = await _RATE_REDIS.eval(
        script, 1, key, time.time() - 60, limit, time.time(), str(time.time_ns())
    )
    return int(allowed) == 0


@app.middleware("http")
async def enforce_security_boundaries(request: Request, call_next):
    """Apply API authentication, conservative rate limits and baseline headers."""
    path = request.url.path
    protected = path.startswith("/api/v1/") or path == "/media" or path.startswith("/media/")
    user = None

    # Reject oversized declared request bodies before FastAPI buffers/parses them.
    # Reverse proxies must enforce the same or a stricter limit for chunked bodies.
    content_length = request.headers.get("content-length")
    if content_length:
        try:
            if int(content_length) < 0:
                raise ValueError()
        except ValueError:
            from starlette.responses import JSONResponse
            return JSONResponse(status_code=400, content={"detail": "Invalid Content-Length."})
        max_body_bytes = 2 * 1024 * 1024 * 1024 + 1024 * 1024 if path.endswith("/assets/upload") else 50 * 1024 * 1024
        if int(content_length) > max_body_bytes:
            from starlette.responses import JSONResponse
            return JSONResponse(status_code=413, content={"detail": "Request body exceeds the configured upload limit."})

    if protected:
        worker_endpoint = path in {
            "/api/v1/platform/workers/claim",
            "/api/v1/platform/workers/queue-dispatch",
            "/api/v1/platform/workers/storage/maintain",
        } or (
            path.startswith("/api/v1/platform/workers/") and
            path.rsplit("/", 1)[-1] in {"complete", "fail"}
        )
        signed_webhook = path.startswith(_WEBHOOK_PREFIX)
        if path not in _PUBLIC_API_PATHS and not worker_endpoint and not signed_webhook:
            try:
                user = current_user(request.headers.get("authorization"))
            except HTTPException as exc:
                from starlette.responses import JSONResponse
                return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail})

        # The per-process limiter is a safety net, not a substitute for a
        # shared Redis/API-gateway limiter in a multi-worker deployment.
        identity = (user["id"] if user else request.client.host if request.client else "unknown")
        if path in {"/api/v1/platform/auth/login", "/api/v1/platform/auth/refresh"}:
            limit = 10
            bucket_scope = path
        elif path == "/api/v1/platform/auth/register":
            limit = 5
            bucket_scope = path
        else:
            limit = 10 if path.startswith(("/api/v1/media/", "/api/v1/render", "/api/v1/studio/")) else 120
            bucket_scope = path.split("/")[3] if len(path.split("/")) > 3 else path
        bucket_key = (identity, bucket_scope)
        try:
            if os.getenv("HIFIELD_REDIS_URL", "").strip():
                exceeded = await _distributed_rate_limit_exceeded(identity, bucket_scope, limit)
            else:
                now = time.monotonic()
                with _RATE_LOCK:
                    bucket = _RATE_BUCKETS[bucket_key]
                    while bucket and now - bucket[0] > 60:
                        bucket.popleft()
                    exceeded = len(bucket) >= limit
                    if not exceeded:
                        bucket.append(now)
        except Exception:
            from starlette.responses import JSONResponse
            return JSONResponse(status_code=503, content={"detail": "Shared rate limiting is unavailable."})
        if exceeded:
            from starlette.responses import JSONResponse
            response = JSONResponse(status_code=429, content={"detail": "Rate limit exceeded. Try again shortly."})
            response.headers["Retry-After"] = "60"
            return response

        if user and path.startswith("/media/"):
            # Only serve media whose owner can be proven. Render outputs are
            # checked against the render-job owner; project artifacts are
            # checked against the owning project. Unindexed root-level media
            # is deliberately denied until it is migrated to an owner-aware
            # asset catalog (prevents one account guessing another URL).
            parts = [part for part in path.split("/") if part]
            allowed_project_media = {
                "facial_animations", "performance_director", "action_blocking",
                "choreography", "interaction_solves", "camera_paths",
                "rig_manifests", "character_meshes",
            }
            authorized = False
            if len(parts) == 3 and parts[1] == "videos":
                from .video import video_job_owned_by
                video_id = parts[2][:-4] if parts[2].endswith(".mp4") else ""
                authorized = bool(video_id and video_job_owned_by(video_id, user["id"]))
            elif len(parts) == 3 and parts[1] == "renders":
                filename = parts[2]
                render_id = filename[:-4] if filename.endswith(".mp4") else ""
                if render_id:
                    from .render_queue import get_job
                    try:
                        get_job(render_id, user["id"])
                        authorized = True
                    except FileNotFoundError:
                        pass
            elif len(parts) >= 4 and parts[1] in allowed_project_media:
                authorized = project_owned_by(parts[2], user["id"])
            elif len(parts) >= 4 and parts[1] == "characters":
                safe_user = "".join(ch for ch in str(user["id"]) if ch.isalnum() or ch in "-_")[:80] or "user"
                authorized = parts[2] == safe_user and all(
                    part and part not in {".", ".."} and all(ch.isalnum() or ch in "-_." for ch in part)
                    for part in parts[2:]
                )
            if not authorized:
                from starlette.responses import JSONResponse
                return JSONResponse(status_code=404, content={"detail": "Media not found."})
        if user and path.startswith("/api/v1/projects/"):
            parts = [part for part in path.split("/") if part]
            if len(parts) >= 4:
                project_id = parts[3]
                if not project_owned_by(project_id, user["id"]):
                    from starlette.responses import JSONResponse
                    return JSONResponse(status_code=404, content={"detail": "Project not found."})
        if user:
            request.state.hifield_user = user

    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    response.headers.setdefault("Cache-Control", "no-store" if protected else "public, max-age=60")
    return response

@app.on_event("startup")
async def start_background_workers():
    global _RATE_REDIS, _RATE_REDIS_ERROR
    redis_url = os.getenv("HIFIELD_REDIS_URL", "").strip()
    if redis_url:
        try:
            from redis.asyncio import Redis
            _RATE_REDIS = Redis.from_url(redis_url, socket_connect_timeout=2, socket_timeout=2)
            await _RATE_REDIS.ping()
            _RATE_REDIS_ERROR = None
        except Exception:
            _RATE_REDIS = None
            _RATE_REDIS_ERROR = "unavailable"
    init_platform()
    init_commercial()
    initialize_projects()
    initialize_continuity()
    initialize_visual_profiles()
    if os.getenv("HIFIELD_RENDER_WORKER_MODE", "embedded").strip().lower() == "embedded":
        start_render_worker()


@app.on_event("shutdown")
async def close_shared_rate_limiter():
    global _RATE_REDIS
    if _RATE_REDIS is not None:
        await _RATE_REDIS.aclose()
        _RATE_REDIS = None
    stop_render_worker()


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "PUT"],
    allow_headers=["Content-Type", "Authorization"],
)

@app.get("/ready")
async def readiness():
    """Dependency readiness for deployment monitors; never expose secret values."""
    checks = {}
    cloud_mode = any(
        os.getenv(key, "sqlite").strip().lower() == "supabase"
        for key in (
            "HIFIELD_AUTH_BACKEND",
            "HIFIELD_PLATFORM_DATA_BACKEND",
            "HIFIELD_PROJECTS_BACKEND",
            "HIFIELD_RENDER_QUEUE_BACKEND",
            "HIFIELD_MEDIA_STORAGE_BACKEND",
        )
    )
    if cloud_mode:
        try:
            from .supabase_storage import storage_configured, get_supabase_client
            if not storage_configured():
                raise RuntimeError("Supabase backend credentials are not configured.")
            get_supabase_client().table("hifield_users").select("id").limit(1).execute()
            checks["supabase"] = "ok"
        except Exception:
            checks["supabase"] = "unavailable"
    else:
        checks["supabase"] = "not_required"

    redis_required = bool(os.getenv("HIFIELD_REDIS_URL", "").strip()) or bool(os.getenv("RENDER"))
    if redis_required:
        try:
            if _RATE_REDIS is None or _RATE_REDIS_ERROR:
                raise RuntimeError("Shared rate limiter is unavailable.")
            await _RATE_REDIS.ping()
            checks["rate_limiter"] = "ok"
        except Exception:
            checks["rate_limiter"] = "unavailable"
    else:
        checks["rate_limiter"] = "not_required"

    import shutil
    checks["ffmpeg"] = "ok" if shutil.which(settings.ffmpeg_path) or Path(settings.ffmpeg_path).is_file() else "unavailable"
    failed = [name for name, status in checks.items() if status == "unavailable"]
    if failed:
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "checks": checks}


@app.get("/health")
def health():
    return {
        "status": "ok",
        "engine": "hifield",
        "provider_configured": bool(settings.api_key and settings.model),
        "image_provider_configured": bool(settings.api_key and settings.image_model),
        "video_provider_configured": bool(settings.video_api_key and settings.video_model),
        "video_repair_provider_configured": bool(settings.video_api_key and settings.video_repair_model == "kwaivgi/kling-v3-omni-video" and settings.public_base_url.startswith("https://")),
        "video_repair_model": settings.video_repair_model,
        "semantic_vision_configured": bool(settings.api_key and settings.vision_model),
        "semantic_vision_model": settings.vision_model,
        "audio_provider_configured": bool(settings.api_key and settings.audio_model),
        "character_3d_provider": "meshy",
        "character_3d_provider_configured": bool(settings.meshy_api_key),
        "character_3d_model": settings.meshy_model,
        "render_engine": "ffmpeg",
        "ffmpeg_configured": __import__("shutil").which(settings.ffmpeg_path) is not None or Path(settings.ffmpeg_path).is_file(),
        "provider_adapter": settings.provider,
    }

@app.post("/api/v1/story/package", response_model=GenerationResult)
def create_story_package(request: StoryPackageRequest):
    try:
        content = build_story_package(request.model_dump())
        return GenerationResult(
            provider=settings.provider,
            model=settings.model,
            generation_type="story_package",
            content=content,
        )
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Unexpected creative engine failure.") from exc

@app.post("/api/v1/studio/run", response_model=GenerationResult)
def run_studio_workflow(request: StudioTaskRequest, request_context: Request):
    """Run one structured creative workflow through Hifield's orchestration layer."""
    try:
        task_context = dict(request.context or {})
        project_id = task_context.get("project_id")
        user = getattr(request_context, "state", None)
        user = getattr(user, "hifield_user", None)
        if project_id and (not user or not project_owned_by(project_id, user["id"])):
            raise FileNotFoundError("Project not found.")
        if project_id:
            task_context["canonical_continuity"] = (supabase_database.continuity_context(project_id, user["id"]) if settings.project_backend == "supabase" else continuity_context(project_id))
            task_context["visual_identity"] = visual_identity_context(project_id)
        content = run_studio_task(
            request.task,
            request.brief.model_dump(),
            task_context,
        )
        return GenerationResult(
            provider=settings.provider,
            model=settings.model,
            generation_type=request.task,
            content=content,
        )
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Unexpected creative engine failure.") from exc


@app.post("/api/v1/media/images")
def create_image(request: ImageGenerationRequest, request_context: Request):
    try:
        user = request_context.state.hifield_user
        return generate_image(request.prompt, request.size, request.quality, owner_id=user["id"])
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/media/videos")
def create_video(request: VideoGenerationRequest, request_context: Request):
    try:
        user = request_context.state.hifield_user
        result = submit_video_job(request.model_dump(), owner_id=user["id"])
        record_usage_event(user["id"], "video_generation", result.get("provider", "replicate"), result.get("model", settings.video_model or "configured-video-model"), request.duration_seconds, "seconds", {"aspect_ratio": request.aspect_ratio, "job_id": result.get("job_id"), "route_attempts": result.get("route_attempts", 1)})
        return result
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VideoProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/v1/media/videos/status")
def video_status(request: VideoJobStatusRequest, request_context: Request):
    try:
        user = request_context.state.hifield_user
        return refresh_video_job(request.job_id, user_id=user["id"])
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Video job not found.") from exc
    except VideoProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/media/speech")
def create_speech(request: SpeechGenerationRequest, request_context: Request):
    try:
        user = request_context.state.hifield_user
        result = generate_speech(request.text, request.voice, request.instructions, user_id=user["id"])
        if str(result.get("url", "")).startswith("supabase-object://"):
            from .supabase_storage import create_signed_download_url_for_key
            result["storage_ref"] = result["url"]
            result["url"] = create_signed_download_url_for_key(
                result["storage_object_key"], expires_in=300
            )
        return result
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AudioProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/render")
def create_render(request: RenderRequest, request_context: Request):
    try:
        user = request_context.state.hifield_user
        for clip in request.clips:
            if not account_media_url_owned(clip.url, user["id"]):
                raise HTTPException(status_code=404, detail="Render media not found.")
        return submit_render(request.model_dump(), request.title, request.width, request.height, request.fps, owner_id=user["id"])
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/render/{job_id}")
def render_status(job_id: str, request_context: Request):
    try:
        user = request_context.state.hifield_user
        return get_render_status(job_id, user["id"])
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Render job not found.") from exc


@app.post("/api/v1/render/{job_id}/retry")
def retry_render_job(job_id: str, request_context: Request):
    try:
        user = request_context.state.hifield_user
        return retry_render(job_id, user["id"])
    except RenderError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Render job not found.") from exc


@app.post("/api/v1/projects", status_code=201)
def create_project_record(request: ProjectCreate, request_context: Request):
    user = request_context.state.hifield_user
    if settings.project_backend == "supabase":
        return supabase_database.create_project(request.model_dump(), user["id"])
    return create_project(request.model_dump(), user_id=user["id"])


@app.get("/api/v1/projects")
def get_project_records(request_context: Request):
    user = request_context.state.hifield_user
    if settings.project_backend == "supabase":
        return supabase_database.list_projects(user["id"])
    return list_projects(user_id=user["id"])


@app.get("/api/v1/projects/{project_id}")
def get_project_record(project_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            project = supabase_database.get_project(project_id, user["id"])
            project["assets"] = supabase_database.list_assets(project_id, user["id"])
        else:
            project = get_project(project_id)
            project["assets"] = list_assets(project_id)
        return project
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.patch("/api/v1/projects/{project_id}")
def patch_project_record(project_id: str, request: ProjectUpdate, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.update_project(project_id, user["id"], request.model_dump(exclude_unset=True))
        return update_project(project_id, request.model_dump(exclude_unset=True))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.delete("/api/v1/projects/{project_id}")
def remove_project_record(project_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.delete_project(project_id, user["id"])
        return delete_project(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.post("/api/v1/projects/{project_id}/assets", status_code=201)
def create_project_asset(project_id: str, request: ProjectAssetCreate, request_context: Request):
    user = request_context.state.hifield_user
    if request.media_url:
        media_key = request.media_url.removeprefix("supabase-object://")
        key_parts = media_key.split("/", 2)
        if (len(key_parts) != 3 or key_parts[0] != user["id"] or key_parts[1] != project_id):
            raise HTTPException(status_code=404, detail="Project asset not found.")
        try:
            from .supabase_storage import object_key
            if object_key(key_parts[0], key_parts[1], key_parts[2]) != media_key:
                raise ValueError("Invalid media key.")
        except ValueError as exc:
            raise HTTPException(status_code=404, detail="Project asset not found.") from exc
    try:
        if settings.project_backend == "supabase":
            return supabase_database.add_asset(project_id, request.model_dump(), user["id"])
        return add_asset(project_id, request.model_dump())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc





@app.post("/api/v1/projects/{project_id}/assets/upload", status_code=201)
def upload_project_asset(
    project_id: str,
    request_context: Request,
    file: UploadFile = File(...),
    asset_type: str = Form("video"),
    name: str = Form(""),
):
    """Stream a project asset into private Supabase Storage and register its object reference."""
    user = request_context.state.hifield_user
    allowed_types = {"character", "world", "scene", "shot", "storyboard", "image", "video", "audio", "document", "render", "other"}
    allowed_mime = {
        "video/mp4", "video/webm",
        "image/jpeg", "image/png", "image/webp",
        "audio/mpeg", "audio/wav", "audio/x-wav", "audio/mp4", "audio/ogg",
        "application/json",
    }
    if asset_type not in allowed_types:
        raise HTTPException(status_code=422, detail="Unsupported project asset type.")
    content_type = (file.content_type or "application/octet-stream").lower()
    if content_type not in allowed_mime:
        raise HTTPException(status_code=415, detail="This file type is not supported for project assets.")
    if not settings.supabase_url or not settings.supabase_service_role_key:
        raise HTTPException(status_code=503, detail="Private Supabase Storage is not configured.")
    scanner_url = os.getenv("HIFIELD_MALWARE_SCAN_URL", "").strip()
    scanner_token = os.getenv("HIFIELD_MALWARE_SCAN_TOKEN", "").strip()
    if not scanner_url or not scanner_token:
        raise HTTPException(status_code=503, detail="Malware scanner is not configured; project uploads remain disabled.")
    from urllib.parse import urlsplit
    scanner_parsed = urlsplit(scanner_url)
    if scanner_parsed.scheme != "https" or not scanner_parsed.hostname or scanner_parsed.username or scanner_parsed.password:
        raise HTTPException(status_code=503, detail="Malware scanner must use a trusted HTTPS endpoint.")
    original_name = Path(file.filename or "asset").name
    suffix = Path(original_name).suffix.lower()
    if len(suffix) > 16 or any(ch not in ".abcdefghijklmnopqrstuvwxyz0123456789" for ch in suffix):
        raise HTTPException(status_code=422, detail="Invalid asset file extension.")
    asset_name = (name or Path(original_name).stem or "Project asset").strip()[:200]
    temp_path = None
    uploaded = None
    object_filename = "assets/" + uuid.uuid4().hex + suffix
    total = 0
    try:
        from .platform_services import upload_signature_matches
        prefix = file.file.read(4096)
        file.file.seek(0)
        if not upload_signature_matches(content_type, prefix):
            raise HTTPException(status_code=415, detail="Uploaded file signature does not match its declared media type.")
        with tempfile.NamedTemporaryFile(prefix="hifield-upload-", suffix=suffix, delete=False) as temp:
            temp_path = Path(temp.name)
            while True:
                chunk = file.file.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > 2 * 1024 * 1024 * 1024:
                    raise HTTPException(status_code=413, detail="Project asset exceeds the 2 GB upload limit.")
                temp.write(chunk)
        if total == 0:
            raise HTTPException(status_code=422, detail="Uploaded asset is empty.")
        from .supabase_storage import upload_file, delete_object
        uploaded = upload_file(user["id"], project_id, object_filename, temp_path, content_type)
        from .supabase_storage import create_signed_download_url
        import urllib.request
        signed_url = create_signed_download_url(user["id"], project_id, object_filename, expires_in=300)
        scan_payload = json.dumps({
            "asset_id": uuid.uuid4().hex, "storage_provider": "supabase",
            "bucket": uploaded["bucket"], "object_key": uploaded["key"],
            "signed_download_url": signed_url, "content_type": content_type,
            "size_bytes": total,
        }).encode("utf-8")
        scan_request = urllib.request.Request(
            scanner_url, data=scan_payload, method="POST",
            headers={"Authorization": "Bearer " + scanner_token, "Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(scan_request, timeout=45) as scan_response:
                scan_result = json.loads(scan_response.read(16384).decode("utf-8"))
        except Exception as exc:
            raise HTTPException(status_code=503, detail="Malware scanner unavailable; uploaded asset was not activated.") from exc
        verdict = str(scan_result.get("verdict", "")).lower()
        digest = str(scan_result.get("scanned_sha256", "")).lower()
        parser = str(scan_result.get("parser", "")).strip()
        valid_scan = (verdict == "clean" and scan_result.get("format_valid") is True and
                      len(digest) == 64 and all(ch in "0123456789abcdef" for ch in digest) and bool(parser))
        if not valid_scan:
            status_code = 422 if verdict == "infected" else 503
            raise HTTPException(status_code=status_code, detail="Asset failed malware, parser or integrity validation; it was not activated.")
        payload = {
            "asset_type": asset_type,
            "name": asset_name,
            "media_url": "supabase-object://" + uploaded["key"],
            "metadata": {"storage": "supabase", "bucket": uploaded["bucket"],
                         "object_key": uploaded["key"], "content_type": content_type,
                         "size_bytes": total, "original_filename": original_name[:240],
                         "scan_status": "available", "scanned_sha256": digest, "scanner_parser": parser},
        }
        if settings.project_backend == "supabase":
            return supabase_database.add_asset(project_id, payload, user["id"])
        return add_asset(project_id, payload)
    except FileNotFoundError as exc:
        if uploaded:
            try:
                from .supabase_storage import delete_object
                delete_object(user["id"], project_id, object_filename)
            except Exception:
                pass
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except HTTPException:
        if uploaded:
            try:
                from .supabase_storage import delete_object
                delete_object(user["id"], project_id, object_filename)
            except Exception:
                pass
        raise
    except Exception as exc:
        if uploaded:
            try:
                from .supabase_storage import delete_object
                delete_object(user["id"], project_id, object_filename)
            except Exception:
                pass
        raise HTTPException(status_code=502, detail="Private project asset upload failed.") from exc
    finally:
        file.file.close()
        if temp_path:
            temp_path.unlink(missing_ok=True)


@app.get("/api/v1/projects/{project_id}/assets")
def get_project_assets(project_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            records = supabase_database.list_assets(project_id, user["id"])
            from .supabase_storage import create_signed_download_url_for_key
            for record in records:
                key = (record.get("metadata") or {}).get("object_key") or record.get("media_url", "")
                key = key.removeprefix("supabase-object://")
                parts = str(key).split("/", 2)
                if len(parts) == 3 and parts[0] == user["id"] and parts[1] == project_id:
                    try:
                        record["signed_url"] = create_signed_download_url_for_key(key, expires_in=300)
                    except Exception:
                        record["signed_url"] = None
                else:
                    record["signed_url"] = None
            return records
        return list_assets(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.delete("/api/v1/projects/{project_id}/assets/{asset_id}")
def remove_project_asset(project_id: str, asset_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend != "supabase":
            raise HTTPException(status_code=503, detail="Private asset deletion requires the Supabase project backend.")
        asset = supabase_database.get_asset(project_id, asset_id, user["id"])
        metadata = asset.get("metadata") or {}
        key = metadata.get("object_key") or asset.get("media_url", "")
        key = str(key).removeprefix("supabase-object://")
        parts = key.split("/", 2)
        if len(parts) != 3 or parts[0] != user["id"] or parts[1] != project_id:
            raise HTTPException(status_code=404, detail="Project asset not found.")
        from .supabase_storage import delete_object
        delete_object(user["id"], project_id, parts[2])
        supabase_database.delete_asset(project_id, asset_id, user["id"])
        return {"asset_id": asset_id, "deleted": True}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project asset not found.") from exc


@app.get("/api/v1/projects/{project_id}/workspace")
def read_project_workspace(project_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            project = supabase_database.get_project(project_id, user["id"])
            workspace = project.get("data", {}).get("workspace", {})
        else:
            workspace = get_workspace(project_id)
        return {"project_id": project_id, "workspace": workspace}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.put("/api/v1/projects/{project_id}/workspace")
def write_project_workspace(project_id: str, workspace: dict, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            project = supabase_database.get_project(project_id, user["id"])
            data = project.get("data", {})
            data["workspace"] = workspace
            project = supabase_database.update_project(project_id, user["id"], {"data": data})
        else:
            project = save_workspace(project_id, workspace)
        return {"project_id": project_id, "updated_at": project["updated_at"], "saved": True}
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.get("/api/v1/projects/{project_id}/continuity")
def get_continuity(project_id: str, request_context: Request, status: str | None = None):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.list_continuity_facts(project_id, user["id"], status)
        return list_continuity_facts(project_id, status)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.get("/api/v1/projects/{project_id}/continuity/context")
def get_continuity_context(project_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.continuity_context(project_id, user["id"])
        return continuity_context(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc


@app.post("/api/v1/projects/{project_id}/continuity", status_code=201)
def add_continuity(project_id: str, request: ContinuityFactCreate, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.create_continuity_fact(project_id, request.model_dump(), user["id"])
        return create_continuity_fact(project_id, request.model_dump())
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.patch("/api/v1/projects/{project_id}/continuity/{fact_id}")
def patch_continuity(project_id: str, fact_id: str, request: ContinuityFactUpdate, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.update_continuity_fact(project_id, fact_id, user["id"], request.model_dump(exclude_unset=True))
        return update_continuity_fact(project_id, fact_id, request.model_dump(exclude_unset=True))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Continuity fact not found.") from exc


@app.delete("/api/v1/projects/{project_id}/continuity/{fact_id}")
def remove_continuity(project_id: str, fact_id: str, request_context: Request):
    user = request_context.state.hifield_user
    try:
        if settings.project_backend == "supabase":
            return supabase_database.delete_continuity_fact(project_id, fact_id, user["id"])
        return delete_continuity_fact(project_id, fact_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Continuity fact not found.") from exc


@app.post("/api/v1/visual/compare")
def compare_visual_consistency(request: VisualCompareRequest):
    try:
        return compare_visuals(request.reference_url, request.candidate_url, request.entity_name)
    except VisualComparisonError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/projects/{project_id}/visual-profiles")
def get_visual_identity_profiles(project_id: str):
    try: return list_visual_profiles(project_id)
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

@app.post("/api/v1/projects/{project_id}/visual-profiles", status_code=201)
def add_visual_identity_profile(project_id: str, request: VisualIdentityProfileCreate):
    try: return create_visual_profile(project_id, request.model_dump())
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VisualProfileError as exc: raise HTTPException(status_code=409, detail=str(exc)) from exc
    except VisualComparisonError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.patch("/api/v1/projects/{project_id}/visual-profiles/{profile_id}")
def patch_visual_identity_profile(project_id: str, profile_id: str, request: VisualIdentityProfileUpdate):
    try: return update_visual_profile(project_id, profile_id, request.model_dump(exclude_unset=True))
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VisualComparisonError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.delete("/api/v1/projects/{project_id}/visual-profiles/{profile_id}")
def remove_visual_identity_profile(project_id: str, profile_id: str):
    try: return delete_visual_profile(project_id, profile_id)
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

@app.get("/api/v1/projects/{project_id}/visual-checks")
def get_visual_identity_checks(project_id: str, profile_id: str | None = None):
    try: return list_visual_checks(project_id, profile_id)
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc

@app.post("/api/v1/projects/{project_id}/visual-profiles/{profile_id}/compare")
def compare_visual_identity_profile(project_id: str, profile_id: str, request: VisualIdentityCheckRequest):
    try:
        profile = get_visual_profile(project_id, profile_id)
        report = compare_visuals(profile["reference_image_url"], request.candidate_image_url, profile["name"])
        saved = save_visual_check(project_id, profile_id, request.candidate_image_url, report)
        return saved
    except FileNotFoundError as exc: raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VisualComparisonError as exc: raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/video-continuity/scan")
def run_video_continuity_scan(project_id: str, request: VideoContinuityScanRequest):
    try:
        profiles = list_visual_profiles(project_id)
        if not any(item.get("status") == "active" for item in profiles):
            raise HTTPException(status_code=409, detail="Create at least one active visual identity profile before scanning a video.")
        report = scan_video(request.video_url, profiles, request.sample_interval_seconds, request.similarity_threshold)
        return save_video_continuity_scan(project_id, report)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VideoContinuityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.get("/api/v1/projects/{project_id}/video-continuity/scans")
def get_video_continuity_scans(project_id: str):
    try:
        return list_video_continuity_scans(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/shot-repairs")
def create_shot_repair(project_id: str, request: ShotRepairRequest):
    """Regenerate a flagged shot using the selected canonical identity as text guidance."""
    try:
        scan_record = get_video_continuity_scan(project_id, request.scan_id)
        scan_report = scan_record["report"]
        target_frame = next((item for item in scan_report.get("frames", []) if item.get("frame_index") == request.frame_index), None)
        if target_frame is None or abs(float(target_frame.get("timestamp_seconds", -1)) - request.timestamp_seconds) > 0.05:
            raise HTTPException(status_code=422, detail="The selected frame does not match the saved continuity scan.")
        if not any(item.get("profile_id") == request.profile_id for item in target_frame.get("flagged_entities", [])):
            raise HTTPException(status_code=422, detail="The selected identity was not flagged in this frame.")
        profile = get_visual_profile(project_id, request.profile_id)
        if profile.get("status") != "active":
            raise HTTPException(status_code=409, detail="The selected visual identity profile is not active.")
        identity = (
            f"CANONICAL IDENTITY LOCK — {profile['entity_type']} {profile['name']}: "
            f"{profile.get('description', '')}. "
            f"Structured visual attributes: {profile.get('visual_attributes', {})}. "
            "Preserve this identity, costume, silhouette, distinctive marks and props. "
            "Do not redesign the entity."
        )
        repair_prompt = (
            f"{request.prompt.strip()}\n\n"
            f"SHOT REPAIR CONTEXT: replacing a continuity-flagged shot at "
            f"{request.timestamp_seconds:.2f} seconds (frame {request.frame_index}) "
            f"from scan {request.scan_id}. Recreate the intended action and composition "
            "while correcting the named identity drift. Maintain natural motion, "
            f"screen direction, lighting and scene geography.\n\n{identity}"
        )[:3900]
        if not settings.public_base_url.startswith("https://"):
            raise HTTPException(status_code=503, detail="Multi-reference repair requires HIFIELD_PUBLIC_BASE_URL set to the public HTTPS origin serving Hifield media.")
        refs = prepare_repair_references(
            scan_record["video_url"], request.timestamp_seconds, request.profile_id,
            profile["reference_image_url"], settings.public_base_url
        )
        repair_prompt = (
            f"{repair_prompt}\n\n"
            "EDIT <<<video_1>>> as the base footage. Preserve its original action, timing, actor movement, "
            "camera movement, composition, screen direction, environment and lighting. Correct "
            "only the named identity drift using <<<image_1>>> as the canonical character reference. "
            "Use <<<image_2>>> and <<<image_3>>> as preceding and following shot context references. "
            "Do not change unrelated subjects, props, set dressing or action."
        )[:3900]
        result = submit_kling_omni_repair({
            "prompt": repair_prompt,
            "duration_seconds": int(round(refs["segment_duration_seconds"])),
            "aspect_ratio": request.aspect_ratio,
            "reference_video_url": refs["reference_video_url"],
            "reference_image_urls": refs["reference_image_urls"],
            "video_reference_type": "base",
        })
        result["repair_context"] = {
            "project_id": project_id, "scan_id": request.scan_id,
            "frame_index": request.frame_index,
            "timestamp_seconds": request.timestamp_seconds,
            "profile_id": profile["profile_id"],
            "profile_name": profile["name"],
            "repair_prompt": repair_prompt,
            "conditioning_mode": "kling-omni-base-video-edit-with-multi-reference-images",
            "reference_video_url": refs["source_segment_url"],
            "reference_image_urls": refs["neighbor_frame_urls"],
            "neighbor_reference_urls": refs["neighbor_frame_urls"],
            "segment_start_seconds": refs["segment_start_seconds"],
            "duration_seconds": refs["segment_duration_seconds"],
            "approval_required": True
        }
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VideoProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except VideoContinuityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/shot-repairs/evaluate")
def evaluate_shot_repair(project_id: str, request: ShotRepairEvaluationRequest):
    try:
        scan_record = get_video_continuity_scan(project_id, request.scan_id)
        profile = get_visual_profile(project_id, request.profile_id)
        if profile.get("status") != "active":
            raise HTTPException(status_code=409, detail="The selected identity profile is not active.")
        report = evaluate_replacement_video(
            request.replacement_video_url, [profile],
            request.neighbor_reference_urls,
        )
        report["scan_id"] = request.scan_id
        report["profile_id"] = request.profile_id
        return report
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VideoContinuityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/temporal-continuity/evaluate")
def evaluate_temporal_project_continuity(project_id: str, request: TemporalContinuityRequest):
    try:
        profiles = list_visual_profiles(project_id)
        if not any(item.get("status") == "active" for item in profiles):
            raise HTTPException(status_code=409, detail="Create at least one active visual identity profile before temporal analysis.")
        report = evaluate_temporal_continuity(request.video_url, profiles)
        report["project_id"] = project_id
        return report
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except VideoContinuityError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/motion-tracking/track")
def run_project_motion_tracking(project_id: str, request: MotionTrackingRequest):
    try:
        report = track_video_motion(
            project_id, request.video_url, request.sample_fps,
            request.confidence, request.max_frames
        )
        return report
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MotionTrackingUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/projects/{project_id}/motion-tracking/reports")
def get_project_motion_tracking_reports(project_id: str):
    try:
        return list_motion_tracking_reports(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/character-reidentification/run")
def run_character_reidentification(project_id: str):
    try:
        return reidentify_project_tracks(project_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/character-performance/analyze")
def run_character_performance(project_id: str, request: CharacterPerformanceRequest):
    try:
        return analyze_character_performance(
            project_id, request.video_url, request.sample_fps,
            request.max_frames, request.analyze_expressions
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PerformanceEngineUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/motion-retargeting/retarget")
def retarget_project_motion(project_id: str, request: MotionRetargetRequest):
    try:
        return retarget_performance_report(
            project_id, request.performance_id,
            request.target_proportions, request.subject_index, request.smoothing_window
        )
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except MotionRetargetError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc




@app.post("/api/v1/projects/{project_id}/facial-animation/generate", status_code=201)
def generate_project_facial_animation(project_id: str, request: FacialAnimationRequest):
    """Create a project-scoped dialogue-to-viseme animation timeline."""
    try:
        from .projects import get_project
        get_project(project_id)
        result = generate_facial_animation(
            project_id, request.character_name, request.dialogue,
            request.duration_seconds, request.fps, request.emotion, request.delivery
        )
        output_dir = MEDIA_PATH / "facial_animations" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / (result["animation_id"] + ".json")
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        result["animation_url"] = "/media/facial_animations/" + project_id + "/" + result["animation_id"] + ".json"
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        result["blender_script_url"] = "https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_facial_animation.py"
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/facial-animation/align-audio", status_code=201)
def align_project_facial_animation(project_id: str, request: AudioAlignedFacialAnimationRequest):
    """Transcribe a local generated voice asset and align facial keyframes to audio word timestamps."""
    try:
        get_project(project_id)
        result = build_audio_aligned_animation(
            project_id, request.character_name, request.audio_url, request.fps, request.emotion
        )
        output_dir = MEDIA_PATH / "facial_animations" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / (result["animation_id"] + ".json")
        result["animation_url"] = "/media/facial_animations/" + project_id + "/" + result["animation_id"] + ".json"
        result["blender_script_url"] = "https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_facial_animation.py"
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AudioAlignmentError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/performance-director/analyze", status_code=201)
def direct_character_performance(project_id: str, request: CharacterPerformanceDirectorRequest):
    """Analyze a generated voice take and create acoustic performance direction keyframes."""
    try:
        get_project(project_id)
        result = build_character_performance_director(
            project_id, request.character_name, request.audio_url, request.fps, request.acting_intensity, request.performance_style
        )
        output_dir = MEDIA_PATH / "performance_director" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        output_path = output_dir / (result["performance_id"] + ".json")
        result["report_url"] = "/media/performance_director/" + project_id + "/" + result["performance_id"] + ".json"
        result["blender_script_url"] = "https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_performance_director.py"
        output_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (AudioAlignmentError, PerformanceDirectorError) as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/action-blocking/generate", status_code=201)
def generate_project_action_blocking(project_id: str, request: ActionBlockingRequest):
    """Create a procedural action timeline for one project character."""
    try:
        get_project(project_id)
        result = generate_action_blocking(
            project_id, request.character_name,
            [segment.model_dump() for segment in request.segments], request.fps
        )
        output_dir = MEDIA_PATH / "action_blocking" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        result["report_url"] = "/media/action_blocking/" + project_id + "/" + result["animation_id"] + ".json"
        (output_dir / (result["animation_id"] + ".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/choreography/generate", status_code=201)
def generate_project_choreography(project_id: str, request: MultiCharacterChoreographyRequest):
    """Generate synchronized actor tracks, dialogue cues and camera staging hints."""
    try:
        get_project(project_id)
        result = build_choreography(
            project_id,
            [actor.model_dump() for actor in request.actors],
            [cue.model_dump() for cue in request.dialogue],
            request.camera.model_dump(),
            request.fps,
        )
        output_dir = MEDIA_PATH / "choreography" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        result["report_url"] = "/media/choreography/" + project_id + "/" + result["choreography_id"] + ".json"
        (output_dir / (result["choreography_id"] + ".json")).write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.post("/api/v1/projects/{project_id}/interaction/solve", status_code=201)
def solve_project_character_interactions(project_id: str, request: dict):
    """Solve stage-space actor avoidance, hand reach targets and foot locks."""
    try:
        get_project(project_id)
        choreography = request.get("choreography")
        if not isinstance(choreography, dict):
            raise InteractionEngineError("A choreography JSON object is required.")
        if str(choreography.get("project_id", "")) != str(project_id):
            raise InteractionEngineError("Choreography project_id must match the route project.")
        report = solve_interactions(
            choreography,
            props=request.get("props") or [],
            events=request.get("events") or [],
            minimum_actor_separation=request.get("minimum_actor_separation", 0.85),
        )
        output_dir = MEDIA_PATH / "interaction_solves" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        report["report_url"] = "/media/interaction_solves/" + project_id + "/" + report["solve_id"] + ".json"
        (output_dir / (report["solve_id"] + ".json")).write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except InteractionEngineError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Invalid interaction solve request.") from exc


@app.post("/api/v1/projects/{project_id}/camera-path/solve", status_code=201)
def solve_project_camera_path(project_id: str, request: dict):
    """Create a cinematic camera path from the project's current choreography."""
    try:
        get_project(project_id)
        choreography = request.get("choreography")
        if not isinstance(choreography, dict):
            raise CameraDirectorError("A choreography JSON object is required.")
        if str(choreography.get("project_id", "")) != str(project_id):
            raise CameraDirectorError("Choreography project_id must match the route project.")
        if request.get("camera_path"):
            report = validate_camera_path(request["camera_path"])
        else:
            builder = build_safe_camera_path if request.get("safe_framing", False) else build_camera_path
            report = builder(
                choreography,
                movement=request.get("movement", "dolly_in"),
                duration_seconds=request.get("duration_seconds"),
                start_fov=request.get("start_fov", 42),
                end_fov=request.get("end_fov"),
                focus_distance=request.get("focus_distance", 6.0),
                **({"aspect_ratio": request.get("aspect_ratio", 16 / 9),
                    "frame_margin": request.get("frame_margin", 0.08)}
                   if request.get("safe_framing", False) else {}),
            )
        if request.get("camera_path"):
            report["safety_report"] = evaluate_camera_safety(
                choreography, report, obstacles=request.get("obstacles") or [],
                aspect_ratio=request.get("aspect_ratio", 16 / 9),
                frame_margin=request.get("frame_margin", 0.08),
            )
        elif not report.get("safety_report"):
            report["safety_report"] = evaluate_camera_safety(
                choreography, report, obstacles=request.get("obstacles") or [],
                aspect_ratio=request.get("aspect_ratio", 16 / 9),
                frame_margin=request.get("frame_margin", 0.08),
            )
        output_dir = MEDIA_PATH / "camera_paths" / project_id
        output_dir.mkdir(parents=True, exist_ok=True)
        report["report_url"] = "/media/camera_paths/" + project_id + "/" + report["path_id"] + ".json"
        (output_dir / (report["path_id"] + ".json")).write_text(json.dumps(report, indent=2), encoding="utf-8")
        return report
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except CameraDirectorError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="Invalid camera path request.") from exc


@app.post("/api/v1/projects/{project_id}/character-creator/generate", status_code=201)
def generate_character_concept(project_id: str, request: CharacterConceptRequest, request_context: Request):
    """Generate a character turnaround concept and register it as a project identity profile."""
    try:
        user = request_context.state.hifield_user
        from .projects import get_project
        get_project(project_id)
        visual_style = request.visual_style
        prompt = (
            "Create a professional character design turnaround reference sheet for a fictional film character. "
            "Show the SAME character in full-body front, three-quarter and side views, arranged clearly on one clean neutral studio background. "
            "Keep face, body proportions, hairstyle, costume, accessories and colors exactly consistent across views. "
            "Include a clear readable face close-up inset if composition allows. No text, labels, watermarks, logos or extra people. "
            "Production-ready visual development, coherent anatomy, clean silhouette, detailed costume materials. "
            f"Character name: {request.name}. Character design: {request.description}. "
            f"Visual direction: {visual_style}. Costume: {request.costume or 'Design an original costume appropriate to the character.'}. "
            f"Color palette: {request.color_palette or 'Choose a restrained harmonious palette.'}."
        )
        image_result = generate_image(prompt, "1536x1024", request.quality, owner_id=user["id"])
        profile = create_visual_profile(project_id, {
            "entity_type": "character",
            "name": request.name,
            "description": request.description,
            "reference_image_url": image_result["url"],
            "visual_attributes": {
                "visual_style": visual_style,
                "costume": request.costume,
                "color_palette": request.color_palette,
                "generated_turnaround": True,
                "image_model": image_result.get("model"),
            },
        })
        return {
            "character": profile,
            "image": image_result,
            "message": "Character concept generated and saved as a project identity profile.",
            "limitations": [
                "The turnaround is a generated 2D visual reference, not a rigged 3D model.",
                "The image model may introduce small differences between views; approve the reference before production use.",
                "A separate mesh reconstruction and skinning stage is required to create a deformable 3D asset.",
            ],
        }
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Project not found.") from exc
    except VisualProfileError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except VisualComparisonError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.post("/api/v1/projects/{project_id}/character-mesh/create")
def create_project_character_mesh(project_id: str, request: CharacterMeshCreateRequest):
    try:
        rig_dir = MEDIA_PATH / "rig_manifests" / project_id
        rig_path = rig_dir / (request.rig_manifest_id + ".json")
        if not rig_path.is_file():
            raise HTTPException(status_code=404, detail="Rig manifest not found.")
        rig = json.loads(rig_path.read_text(encoding="utf-8"))
        from .character_mesh import create_character_mesh_manifest
        mesh = create_character_mesh_manifest(project_id, rig, request.style)
        mesh_id = uuid.uuid4().hex
        mesh_dir = MEDIA_PATH / "character_meshes" / project_id
        mesh_dir.mkdir(parents=True, exist_ok=True)
        mesh["mesh_id"] = mesh_id
        mesh["mesh_manifest_url"] = "/media/character_meshes/" + project_id + "/" + mesh_id + ".json"
        mesh["rig_manifest_url"] = "/media/rig_manifests/" + project_id + "/" + request.rig_manifest_id + ".json"
        mesh["rig_manifest_path"] = str(rig_path)
        (mesh_dir / (mesh_id + ".json")).write_text(json.dumps(mesh, indent=2), encoding="utf-8")
        return mesh
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

@app.post("/api/v1/projects/{project_id}/rigging-3d/create")
def create_project_3d_rig(project_id: str, request: Rig3DCreateRequest):
    try:
        manifest = create_humanoid_rig_manifest(
            project_id, request.character_name, request.dimensions, request.source_animation_id
        )
        manifest_dir = MEDIA_PATH / "rig_manifests" / project_id
        manifest_dir.mkdir(parents=True, exist_ok=True)
        manifest_id = uuid.uuid4().hex
        manifest_path = manifest_dir / (manifest_id + ".json")
        manifest["manifest_id"] = manifest_id
        manifest["manifest_url"] = "/media/rig_manifests/" + project_id + "/" + manifest_id + ".json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        return manifest
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
