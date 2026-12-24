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

def _download_video(output_url: str, local_id: str) -> str:
    if not output_url.startswith("https://"):
        raise VideoProviderError("Provider output must be an HTTPS URL.")
    try:
        with urllib.request.urlopen(output_url, timeout=settings.request_timeout) as response:
            body = response.read()
        if b"ftyp" not in body[:64]:
            raise VideoProviderError("Provider output did not look like an MP4 video.")
        filename = f"{local_id}.mp4"
        (_jobs_dir() / filename).write_bytes(body)
        return f"/media/videos/{filename}"
    except (urllib.error.URLError, TimeoutError) as exc:
        raise VideoProviderError(f"Could not download generated video: {exc}") from exc

def submit_video_job(data: dict, owner_id: str) -> dict:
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
            output_url = record.pop("provider_output_url", None)
            if record["status"] == "succeeded" and output_url:
                record["video_url"] = _download_video(output_url, local_id)
            (_jobs_dir() / f"{local_id}.json").write_text(json.dumps(record, indent=2), encoding="utf-8")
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
    if not path.exists():
        raise FileNotFoundError(job_id)
    record = json.loads(path.read_text(encoding="utf-8"))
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
            updated["video_url"] = _download_video(provider_url, safe_id)
        record = updated
        path.write_text(json.dumps(record, indent=2), encoding="utf-8")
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
