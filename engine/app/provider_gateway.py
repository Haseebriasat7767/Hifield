"""Task-aware provider routing and retry policy for Hifield's adapter layer.

This module routes requests only between adapters that implement the same request
contract. It deliberately does not pretend that arbitrary vendor APIs are interchangeable.
"""
from __future__ import annotations
import json
import os
from typing import Iterable
from .config import settings

RETRYABLE_HTTP = {408, 409, 425, 429, 500, 502, 503, 504}
SUPPORTED_TASK_ADAPTERS = {
    "text": {"openai_compatible"},
    "image": {"openai_compatible"},
    "speech": {"openai_compatible"},
    "video": {"replicate"},
}

def _routes() -> dict:
    try:
        value = json.loads(os.getenv("HIFIELD_MODEL_ROUTES", "{}"))
        return value if isinstance(value, dict) else {}
    except (TypeError, json.JSONDecodeError):
        return {}

def _fallbacks(task: str) -> list[dict]:
    task_key = "".join(ch for ch in task.upper() if ch.isalnum() or ch == "_")
    raw = os.getenv(f"HIFIELD_{task_key}_MODEL_FALLBACKS", os.getenv("HIFIELD_MODEL_FALLBACKS", ""))
    values = []
    for item in raw.split(","):
        model = item.strip()
        if model:
            values.append({"provider": "openai_compatible", "model": model})
    return values

def candidates(task: str, default_provider: str, default_model: str,
               allow_providers: Iterable[str] | None = None) -> list[dict]:
    """Return ordered, de-duplicated adapter candidates for a modality."""
    routes = _routes()
    entry = routes.get(task) or routes.get("default") or {}
    configured = entry.get("candidates", []) if isinstance(entry, dict) else []
    raw = list(configured) if isinstance(configured, list) else []
    raw.append({"provider": default_provider, "model": default_model})
    if task in ("text", "image", "speech"):
        raw.extend(_fallbacks(task))
    allowed = set(allow_providers or SUPPORTED_TASK_ADAPTERS.get(task, set()))
    result, seen = [], set()
    for item in raw:
        if not isinstance(item, dict):
            continue
        provider, model = item.get("provider"), item.get("model")
        if provider not in allowed or not isinstance(model, str) or not model.strip():
            continue
        # A model override may supply an adapter-specific API base, but never a secret.
        base_url = item.get("base_url")
        if base_url is not None and (not isinstance(base_url, str) or not base_url.startswith("https://")):
            continue
        key = (provider, model.strip(), base_url or "")
        if key in seen:
            continue
        seen.add(key)
        result.append({"provider": provider, "model": model.strip(), "base_url": base_url})
    if not result:
        raise ValueError(f"No supported provider candidates are configured for {task}.")
    return result

def api_base(candidate: dict, default: str) -> str:
    return (candidate.get("base_url") or default).rstrip("/")

def retryable_status(code: int) -> bool:
    return code in RETRYABLE_HTTP

def describe_routes() -> dict:
    output = {}
    for task, (provider, model) in {
        "text": (settings.provider, settings.model),
        "image": (settings.provider, settings.image_model),
        "speech": (settings.provider, settings.audio_model),
        "video": ("replicate", settings.video_model),
    }.items():
        try:
            items = candidates(task, provider, model)
            credential_present = bool(settings.video_api_key) if task == "video" else bool(settings.api_key)
            enabled = bool(getattr(settings, "video_enabled", False)) if task == "video" else True
            missing = []
            if not credential_present:
                missing.append("provider_api_key")
            if not enabled:
                missing.append("explicit_video_opt_in")
            output[task] = {
                "primary": items[0], "fallbacks": items[1:],
                "adapter_support": sorted(SUPPORTED_TASK_ADAPTERS.get(task, set())),
                "configured": bool(items[0].get("model")) and credential_present and enabled,
                "missing_requirements": missing,
            }
        except ValueError as exc:
            output[task] = {"configured": False, "error": str(exc), "fallbacks": []}
    return output
