"""Replicate video prediction adapter. Model input schemas differ; configure a model compatible with prompt, duration, aspect_ratio and optional image."""
import json
import re
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from .config import settings
from .providers import EngineConfigurationError
from .provider_gateway import candidates, api_base, retryable_status

class VideoProviderError(RuntimeError):
    pass

class VideoProviderNetworkError(VideoProviderError):
    pass

class VideoProviderHTTPError(VideoProviderError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code

def _request(url: str, method: str = "GET", payload: dict | None = None, wait: bool = False, api_key: str | None = None):
    headers = {"Authorization": f"Bearer {api_key or settings.video_api_key}", "Content-Type": "application/json"}
    if wait:
        headers["Prefer"] = "wait=5"
    req = urllib.request.Request(url, data=json.dumps(payload).encode() if payload is not None else None, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=settings.request_timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise VideoProviderHTTPError(exc.code, f"Video provider returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise VideoProviderNetworkError(f"Could not reach video provider: {exc}") from exc
    except (ValueError, json.JSONDecodeError) as exc:
        raise VideoProviderError("Video provider returned invalid JSON.") from exc

def _jobs_dir() -> Path:
    path = Path(__file__).resolve().parent.parent / settings.video_dir
    path.mkdir(parents=True, exist_ok=True)
    return path

def _safe_job_id(value: str) -> str:
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,100}", value):
        raise FileNotFoundError(value)
    return value

def _normalise(prediction: dict, local_id: str, request_data: dict | None = None) -> dict:
    status = prediction.get("status", "starting")
    output = prediction.get("output")
    output_url = output[-1] if isinstance(output, list) and output else output if isinstance(output, str) else None
    result = {
        "job_id": local_id, "provider_job_id": prediction.get("id"),
        "status": status, "error": prediction.get("error"),
        "progress": 100 if status == "succeeded" else 0,
        "video_url": None, "prompt": (request_data or {}).get("prompt", ""),
        "model": (request_data or {}).get("model", settings.video_model)
    }
    if status == "succeeded" and isinstance(output_url, str) and output_url.startswith(("https://", "http://")):
        result["provider_output_url"] = output_url
    return result

def _download_video(output_url: str, local_id: str, owner_id: str | None = None,
                   project_id: str | None = None, record: dict | None = None) -> str:
    if not output_url.startswith("https://"):
        raise VideoProviderError("Provider output must be an HTTPS URL.")
    filename = f"{local_id}.mp4"
    local_path = _jobs_dir() / filename
    total = 0
    header = b""
    try:
        with urllib.request.urlopen(output_url, timeout=settings.request_timeout) as response, local_path.open("wb") as output:
            while True:
                chunk = response.read(1024 * 1024)
                if not chunk:
                    break
                if len(header) < 64:
                    header += chunk[:64 - len(header)]
                total += len(chunk)
                if total > 2 * 1024 * 1024 * 1024:
                    raise VideoProviderError("Generated video exceeds the 2 GB media limit.")
                output.write(chunk)
        if b"ftyp" not in header:
            local_path.unlink(missing_ok=True)
            raise VideoProviderError("Provider output did not look like an MP4 video.")
        if settings.media_storage_backend == "supabase":
            if not owner_id:
                raise VideoProviderError("Shared media storage requires an authenticated media owner.")
            from .supabase_storage import upload_file, create_signed_download_url
            project_scope = project_id or "media"
            stored = upload_file(owner_id, project_scope, f"videos/{filename}", local_path, "video/mp4")
            if record is not None:
                record["storage_bucket"] = stored["bucket"]
                record["storage_object_key"] = stored["key"]
            return create_signed_download_url(owner_id, project_scope, f"videos/{filename}", 300)
        return f"/media/videos/{filename}"
    except (urllib.error.URLError, TimeoutError) as exc:
        local_path.unlink(missing_ok=True)
        raise VideoProviderError(f"Could not download generated video: {exc}") from exc


def _durable_provider_tasks_enabled() -> bool:
    return (settings.auth_backend == "supabase" and settings.platform_data_backend == "supabase"
            and bool(settings.supabase_url and settings.supabase_service_role_key))


def _persist_provider_task(record: dict, owner_id: str) -> None:
    if not _durable_provider_tasks_enabled():
        return
    from datetime import datetime, timezone
    from . import supabase_platform_store as store
    store.upsert_provider_task({
        "id": record["job_id"], "user_id": owner_id, "provider": "replicate",
        "provider_job_id": record.get("provider_job_id"), "status": record.get("status", "starting"),
        "model": record.get("model"), "request_payload": record.get("request") or {},
        "provider_metadata": {"status_url": record.get("status_url"),
            "provider_base_url": record.get("provider_base_url") or settings.video_api_base,
            "error": record.get("error"), "progress": record.get("progress", 0),
            "pending_provider_output_url": record.get("pending_provider_output_url")},
        "storage_bucket": record.get("storage_bucket"), "storage_object_key": record.get("storage_object_key"),
        "created_at": record.get("created_at") or datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat(),
    })


def _load_provider_task(job_id: str, user_id: str) -> dict | None:
    if not _durable_provider_tasks_enabled():
        return None
    from . import supabase_platform_store as store
    row = store.get_provider_task(job_id, user_id)
    if not row:
        return None
    metadata = row.get("provider_metadata") or {}
    return {"job_id": row["id"], "owner_id": user_id, "provider_job_id": row.get("provider_job_id"),
        "status": row.get("status"), "model": row.get("model"),
        "request": row.get("request_payload") or {}, "status_url": metadata.get("status_url"),
        "provider_base_url": metadata.get("provider_base_url"), "error": metadata.get("error"),
        "progress": metadata.get("progress", 0), "storage_bucket": row.get("storage_bucket"),
        "storage_object_key": row.get("storage_object_key"), "created_at": row.get("created_at")}


def _resolve_stored_video(record: dict, owner_id: str) -> str | None:
    key = record.get("storage_object_key")
    bucket = record.get("storage_bucket")
    if not key or not bucket:
        return None
    parts = key.split("/", 2)
    if len(parts) != 3 or parts[0] != owner_id:
        raise FileNotFoundError(record.get("job_id", "video"))
    from .supabase_storage import create_signed_download_url
    return create_signed_download_url(owner_id, parts[1], parts[2], 300)


def submit_video_job(data: dict, owner_id: str) -> dict:
    if not getattr(settings, "video_enabled", False):
        raise EngineConfigurationError("Video inference is disabled. Enable HIFIELD_VIDEO_ENABLED only after approving the provider and its costs.")
    if not settings.video_api_key:
        raise EngineConfigurationError("Video generation is not configured. Set HIFIELD_VIDEO_API_KEY and HIFIELD_VIDEO_MODEL in engine/.env.")
    try:
        route = candidates("video", "replicate", settings.video_model, {"replicate"})
    except ValueError as exc:
        raise EngineConfigurationError(str(exc)) from exc
    local_id = uuid.uuid4().hex
    inputs = {"prompt": data["prompt"], "duration": data["duration_seconds"], "aspect_ratio": data["aspect_ratio"]}
    if data.get("image_url"):
        inputs["image"] = data["image_url"]
    last_error = None
    for index, candidate in enumerate(route):
        model = candidate["model"]
        base = api_base(candidate, settings.video_api_base)
        if "/" not in model or any(part in model for part in ("..", "?", "#")):
            raise EngineConfigurationError("Every HIFIELD_MODEL_ROUTES video model must use a Replicate owner/name slug.")
        try:
            prediction = _request(f"{base}/v1/models/{model}/predictions", "POST", {"input": inputs}, True)
            request_data = {**data, "model": model}
            record = _normalise(prediction, local_id, request_data)
            record["status_url"] = prediction.get("urls", {}).get("get")
            record["provider_base_url"] = base
            record["request"] = request_data
            record["route_attempts"] = index + 1
            record["owner_id"] = owner_id
            from datetime import datetime, timezone
            record["created_at"] = datetime.now(timezone.utc).isoformat()
            output_url = record.pop("provider_output_url", None)
            if record["status"] == "succeeded" and output_url:
                record["pending_provider_output_url"] = output_url
            (_jobs_dir() / f"{local_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
            _persist_provider_task(record, owner_id)
            if record.get("pending_provider_output_url"):
                record["video_url"] = _download_video(
                    record["pending_provider_output_url"], local_id, owner_id, data.get("project_id"), record
                )
                record.pop("pending_provider_output_url", None)
                (_jobs_dir() / f"{local_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
                _persist_provider_task(record, owner_id)
            return {k: v for k, v in record.items() if k not in ("request", "status_url", "provider_base_url")}
        except VideoProviderHTTPError as exc:
            last_error = exc
            if not retryable_status(exc.status_code):
                raise
        except VideoProviderNetworkError as exc:
            last_error = exc
    raise last_error or VideoProviderError("No video provider route could complete the request.")

def refresh_video_job(job_id: str, user_id: str) -> dict:
    safe_id = _safe_job_id(job_id)
    path = _jobs_dir() / f"{safe_id}.json"
    if path.exists():
        record = json.loads(path.read_text(encoding="utf-8"))
    else:
        record = _load_provider_task(safe_id, user_id)
        if record is None:
            raise FileNotFoundError(job_id)
    if not user_id or record.get("owner_id") != user_id:
        raise FileNotFoundError(job_id)
    if record.get("status") not in ("succeeded", "failed", "canceled"):
        status_url = record.get("status_url")
        provider_base = record.get("provider_base_url") or settings.video_api_base
        if not status_url or not status_url.startswith(provider_base + "/"):
            raise VideoProviderError("Saved provider status URL is missing or outside the configured provider host.")
        prediction = _request(status_url)
        updated = _normalise(prediction, safe_id, record.get("request"))
        updated["status_url"] = status_url
        updated["provider_base_url"] = provider_base
        updated["request"] = record.get("request", {})
        provider_url = updated.pop("provider_output_url", None)
        if updated["status"] == "succeeded" and provider_url:
            updated["pending_provider_output_url"] = provider_url
        updated["owner_id"] = user_id
        updated["created_at"] = record.get("created_at")
        record = updated
        if path.parent.exists():
            path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        _persist_provider_task(record, user_id)
    if record.get("status") == "succeeded" and record.get("pending_provider_output_url") and not record.get("video_url"):
        record["video_url"] = _download_video(
            record["pending_provider_output_url"], safe_id, user_id,
            record.get("request", {}).get("project_id"), record
        )
        record.pop("pending_provider_output_url", None)
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
        _persist_provider_task(record, user_id)
    if record.get("storage_object_key") and settings.media_storage_backend == "supabase":
        record["video_url"] = _resolve_stored_video(record, user_id)
    return {k: v for k, v in record.items() if k not in ("request", "status_url", "provider_job_id", "provider_base_url")}


def video_job_owned_by(job_id: str, user_id: str) -> bool:
    """Fail closed for missing, legacy, or differently owned video jobs."""
    try:
        safe_id = _safe_job_id(job_id)
        record_path = _jobs_dir() / f"{safe_id}.json"
        if not record_path.is_file():
            return False
        record = json.loads(record_path.read_text(encoding="utf-8"))
        return bool(user_id and record.get("owner_id") == user_id)
    except (OSError, ValueError, json.JSONDecodeError):
        return False
