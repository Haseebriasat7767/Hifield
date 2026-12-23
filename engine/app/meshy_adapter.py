"""Meshy API v2 image-to-3D adapter.

Provider task creation/status are asynchronous. GLB downloads are restricted to
Meshy's asset host and stored locally before the signed provider URL expires.
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any
from .config import settings

API_BASE = "https://api.meshy.ai/openapi/v2"


class MeshyError(RuntimeError):
    pass


def _request(path: str, method: str = "GET", payload: dict | None = None, timeout: int = 60) -> tuple[dict, dict]:
    if not settings.meshy_api_key:
        raise MeshyError("Set HIFIELD_MESHY_API_KEY to enable neural 3D generation.")
    if not path.startswith("/") or ".." in path:
        raise MeshyError("Invalid Meshy API path.")
    body = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        API_BASE + path,
        data=body,
        method=method,
        headers={
            "Authorization": "Bearer " + settings.meshy_api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            raw = response.read(2_000_000)
            return json.loads(raw.decode("utf-8")), dict(response.headers.items())
    except urllib.error.HTTPError as exc:
        detail = exc.read(8000).decode("utf-8", "replace")
        raise MeshyError(f"Meshy API returned HTTP {exc.code}: {detail[:1200]}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise MeshyError(f"Meshy API request failed: {exc}") from exc


def submit_image_to_3d(
    image_url: str,
    *,
    ai_model: str | None = None,
    texture_model: str | None = None,
    pose_mode: str = "a-pose",
    texture_prompt: str = "",
) -> dict[str, Any]:
    if not image_url.startswith("https://"):
        raise MeshyError("Meshy requires a publicly reachable HTTPS image URL. Configure HIFIELD_PUBLIC_BASE_URL for local /media references.")
    model = ai_model or settings.meshy_model
    texture = texture_model or settings.meshy_texture_model
    if model not in {"meshy-7.5", "meshy-7.1", "meshy-t2.5", "meshy-t2", "meshy-t3-preview"}:
        raise MeshyError("Unsupported Meshy model. Choose meshy-7.5, meshy-7.1, meshy-t2.5, meshy-t2 or meshy-t3-preview.")
    if texture not in {"meshy-7", "meshy-n1", "meshy-6-lite"}:
        raise MeshyError("Unsupported Meshy texture model.")
    if pose_mode not in {"a-pose", "t-pose"}:
        raise MeshyError("Character pose must be a-pose or t-pose.")
    if len(texture_prompt) > 800:
        raise MeshyError("Texture prompt must be 800 characters or fewer.")
    payload: dict[str, Any] = {
        "image_url": image_url,
        "ai_model": model,
        "should_texture": True,
        "texture_model": texture,
        "enable_pbr": texture != "meshy-n1",
        "texture_resolution": "2k",
        "target_formats": ["glb", "fbx"],
        "pose_mode": pose_mode,
        "multi_view_thumbnails": True,
        "thumbnail_resolution": 1024,
    }
    if model == "meshy-t3-preview":
        payload["topology"] = "quad"
        payload["auto_polycount"] = True
    if texture_prompt and texture != "meshy-n1":
        payload["texture_prompt"] = texture_prompt
    task, headers = _request("/image-to-3d", "POST", payload, timeout=90)
    task_id = task.get("id")
    if not task_id:
        raise MeshyError("Meshy did not return a task ID.")
    return {
        "provider": "meshy",
        "model": model,
        "texture_model": texture,
        "provider_task_id": str(task_id),
        "status": str(task.get("status", "PENDING")).lower(),
        "progress": int(task.get("progress") or 0),
        "retry_after": int(headers.get("Retry-After", "5") or 5),
        "consumed_credits": task.get("consumed_credits"),
    }


def get_image_to_3d_task(task_id: str) -> dict[str, Any]:
    if not task_id or len(task_id) > 120 or any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in task_id):
        raise MeshyError("Invalid Meshy task ID.")
    task, headers = _request("/tasks/" + task_id, timeout=45)
    output = task.get("output") or {}
    model_urls = output.get("model_urls") or {}
    return {
        "provider": "meshy",
        "provider_task_id": task_id,
        "status": str(task.get("status", "UNKNOWN")).lower(),
        "progress": int(task.get("progress") or 0),
        "task_error": (task.get("task_error") or {}).get("message") if isinstance(task.get("task_error"), dict) else task.get("task_error"),
        "model_url": model_urls.get("glb"),
        "fbx_url": model_urls.get("fbx"),
        "thumbnail_url": output.get("thumbnail_url"),
        "thumbnail_urls": output.get("thumbnail_urls"),
        "face_count": output.get("face_count"),
        "consumed_credits": task.get("consumed_credits"),
        "retry_after": int(headers.get("Retry-After", "5") or 5),
    }


def download_generated_glb(model_url: str, user_id: str, generation_id: str) -> str:
    from urllib.parse import urlparse
    parsed = urlparse(model_url or "")
    if parsed.scheme != "https" or parsed.hostname != "assets.meshy.ai":
        raise MeshyError("Meshy returned an unexpected model download host.")
    req = urllib.request.Request(model_url, headers={"User-Agent": "Hifield/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=180) as response:
            content = response.read(250 * 1024 * 1024 + 1)
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MeshyError(f"Could not download generated GLB: {exc}") from exc
    if len(content) > 250 * 1024 * 1024:
        raise MeshyError("Generated GLB exceeds the 250 MB Hifield asset limit.")
    if len(content) < 12 or content[:4] != b"glTF":
        raise MeshyError("Meshy download is not a valid binary GLB file.")
    safe_user = "".join(ch for ch in user_id if ch.isalnum() or ch in "-_")[:80] or "user"
    folder = Path(__file__).resolve().parent.parent / settings.media_dir / "characters" / safe_user
    folder.mkdir(parents=True, exist_ok=True)
    filename = uuid.uuid4().hex + ".glb"
    destination = folder / filename
    destination.write_bytes(content)
    return "/media/characters/" + safe_user + "/" + filename


def submit_multi_image_to_3d(
    image_urls: list[str],
    *,
    ai_model: str = "meshy-7.5",
    texture_model: str = "meshy-7",
    texture_prompt: str = "",
) -> dict[str, Any]:
    """Submit one-to-four ordered views to Meshy's v2 multi-image endpoint."""
    if not 2 <= len(image_urls) <= 4:
        raise MeshyError("Multi-view reconstruction requires two to four reference images.")
    if any(not isinstance(url, str) or not url.startswith("https://") for url in image_urls):
        raise MeshyError("Every multi-view reference must be a publicly reachable HTTPS URL.")
    if ai_model not in {"meshy-7.5", "meshy-7.1", "meshy-6-lite"}:
        raise MeshyError("Multi-image reconstruction supports meshy-7.5, meshy-7.1 or meshy-6-lite; Smart Topology models are not supported.")
    if texture_model not in {"meshy-7", "meshy-n1"}:
        raise MeshyError("Multi-image texturing supports meshy-7 or meshy-n1.")
    if len(texture_prompt) > 800:
        raise MeshyError("Texture prompt must be 800 characters or fewer.")
    payload: dict[str, Any] = {
        "image_urls": image_urls,
        "ai_model": ai_model,
        "texture_model": texture_model,
        "enable_pbr": texture_model == "meshy-7",
        "texture_resolution": "2k",
        "target_formats": ["glb", "fbx"],
        "should_remesh": True,
        "target_polycount": 30000,
        "multi_view_thumbnails": True,
        "thumbnail_resolution": 1024,
    }
    if ai_model in {"meshy-7.5", "meshy-7.1"}:
        payload["topology"] = "quad"
    if texture_prompt and texture_model == "meshy-7":
        payload["texture_prompt"] = texture_prompt
    task, headers = _request("/multi-image-to-3d", "POST", payload, timeout=90)
    task_id = task.get("id")
    if not task_id:
        raise MeshyError("Meshy did not return a multi-image task ID.")
    return {
        "provider": "meshy",
        "model": ai_model,
        "texture_model": texture_model,
        "generation_mode": "multi_image",
        "provider_task_id": str(task_id),
        "status": str(task.get("status", "PENDING")).lower(),
        "progress": int(task.get("progress") or 0),
        "retry_after": int(headers.get("Retry-After", "5") or 5),
        "consumed_credits": task.get("consumed_credits"),
        "reference_image_count": len(image_urls),
    }


def submit_rigging(
    input_task_id: str,
    *,
    height_meters: float = 1.7,
    skeleton_template: str = "mixamo",
    include_fingers: bool = False,
) -> dict[str, Any]:
    """Submit a separate, explicitly requested humanoid rigging task."""
    if not input_task_id or len(input_task_id) > 120 or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in input_task_id
    ):
        raise MeshyError("Invalid source Meshy task ID.")
    if not 0.3 <= float(height_meters) <= 3.5:
        raise MeshyError("Character height must be between 0.3 and 3.5 meters.")
    allowed = {"meshyrig", "mixamo", "ue5_mannequin", "max_biped", "unity_humanoid", "maya_human_ik", "blender_rigify_basic_human", "cc5_hd_neutral_base", "daz_genesis9"}
    if skeleton_template not in allowed:
        raise MeshyError("Unsupported humanoid skeleton template.")
    payload = {
        "input_task_id": input_task_id,
        "animation_type": "biped",
        "height_meters": float(height_meters),
        "skeleton_template": skeleton_template,
        "include_fingers": bool(include_fingers),
    }
    task, headers = _request("/rigging", "POST", payload, timeout=90)
    task_id = task.get("id")
    if not task_id:
        raise MeshyError("Meshy did not return a rigging task ID.")
    return {
        "provider": "meshy",
        "provider_task_id": str(task_id),
        "status": str(task.get("status", "PENDING")).lower(),
        "progress": int(task.get("progress") or 0),
        "retry_after": int(headers.get("Retry-After", "5") or 5),
        "consumed_credits": task.get("consumed_credits"),
        "skeleton_template": skeleton_template,
        "height_meters": float(height_meters),
    }


def get_rigging_task(task_id: str) -> dict[str, Any]:
    if not task_id or len(task_id) > 120 or any(
        ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_" for ch in task_id
    ):
        raise MeshyError("Invalid Meshy rigging task ID.")
    task, headers = _request("/tasks/" + task_id, timeout=45)
    output = task.get("output") or {}
    animations = output.get("basic_animations") or {}
    return {
        "provider": "meshy",
        "provider_task_id": task_id,
        "status": str(task.get("status", "UNKNOWN")).lower(),
        "progress": int(task.get("progress") or 0),
        "task_error": (task.get("task_error") or {}).get("message") if isinstance(task.get("task_error"), dict) else task.get("task_error"),
        "rigged_glb_url": output.get("rigged_character_glb_url"),
        "rigged_fbx_url": output.get("rigged_character_fbx_url"),
        "walking_glb_url": animations.get("walking_glb_url"),
        "running_glb_url": animations.get("running_glb_url"),
        "consumed_credits": task.get("consumed_credits"),
        "retry_after": int(headers.get("Retry-After", "5") or 5),
    }
