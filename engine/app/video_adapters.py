"""Model-specific Replicate adapter for Kling Video 3.0 Omni shot repair."""
from .config import settings
from .video import _request, _normalise, _download_video, _jobs_dir, _persist_provider_task
from .providers import EngineConfigurationError
from .video import VideoProviderError
import json, uuid


def submit_kling_omni_repair(data: dict, owner_id: str) -> dict:
    if not owner_id:
        raise ValueError("An authenticated owner is required for repair provider jobs.")
    if not settings.video_api_key:
        raise EngineConfigurationError("Set HIFIELD_VIDEO_API_KEY to enable Kling Omni shot repair.")
    model = settings.video_repair_model.strip()
    if model != "kwaivgi/kling-v3-omni-video":
        raise EngineConfigurationError("The current repair adapter supports kwaivgi/kling-v3-omni-video only. Use that slug or implement a matching adapter.")
    refs = data.get("reference_image_urls") or []
    if not 1 <= len(refs) <= 4:
        raise VideoProviderError("Kling Omni repair requires 1–4 public reference images when editing a reference video.")
    if not data.get("reference_video_url", "").startswith("https://"):
        raise VideoProviderError("Kling Omni requires a publicly reachable HTTPS base reference video.")
    inputs = {
        "prompt": data["prompt"],
        "reference_video": data["reference_video_url"],
        "video_reference_type": "base",
        "reference_images": refs,
        "duration": max(3, min(10, int(data["duration_seconds"]))),
        "aspect_ratio": data["aspect_ratio"],
        "mode": "pro",
        "generate_audio": False,
        "keep_original_sound": True,
    }
    prediction = _request(f"{settings.video_api_base}/v1/models/{model}/predictions", "POST", {"input": inputs}, True)
    local_id = uuid.uuid4().hex
    request_data = {**data, "model": model, "provider_input": {**inputs, "reference_video": "[private source segment URL]", "reference_images": ["[private reference URL]" for _ in refs]}}
    record = _normalise(prediction, local_id, {**request_data, "model": model})
    record["model"] = model
    record["status_url"] = prediction.get("urls", {}).get("get")
    record["request"] = request_data
    record["owner_id"] = owner_id
    record["created_at"] = __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat()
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
    return {k: v for k, v in record.items() if k not in ("request", "status_url")}
