"""Opt-in semantic visual QA using a configured OpenAI-compatible vision model.

This is a cost-bearing advisory pass. It never creates a critical/blocking finding;
human review and deterministic release gates remain authoritative.
"""
from __future__ import annotations

import base64
import json
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

from PIL import Image
from .config import settings


class SemanticQualityError(RuntimeError):
    pass


def normalize_semantic_result(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise SemanticQualityError("Vision model response must be a JSON object.")
    findings = []
    for item in raw.get("findings", [])[:12]:
        if not isinstance(item, dict):
            continue
        severity = item.get("severity", "info")
        if severity not in ("info", "warning"):
            severity = "info"
        findings.append({
            "severity": severity,
            "category": str(item.get("category", "visual_artifact"))[:60],
            "description": str(item.get("description", ""))[:500],
            "recommendation": str(item.get("recommendation", ""))[:500],
            "frame_index": max(0, min(2, int(item.get("frame_index", 0) or 0))),
            "confidence": max(0, min(100, float(item.get("confidence", 0) or 0))),
        })
    confidence = max(0, min(100, float(raw.get("confidence", 0) or 0)))
    return {
        "method": "vision_model_semantic_review",
        "status": "completed",
        "model": settings.vision_model,
        "confidence": round(confidence, 1),
        "scene_match": raw.get("scene_match") if raw.get("scene_match") in (True, False, None) else None,
        "summary": str(raw.get("summary", ""))[:1000],
        "composition_notes": [str(x)[:300] for x in raw.get("composition_notes", [])[:8]],
        "findings": findings,
        "blocking": False,
        "human_review_required": True,
    }


def _extract_keyframes(video_path: Path, ffmpeg_path: str) -> list[str]:
    ffmpeg = shutil.which(ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise SemanticQualityError("FFmpeg is required for semantic visual review.")
    with tempfile.TemporaryDirectory(prefix="hifield-semantic-") as folder:
        paths = []
        for index, fraction in enumerate((0.2, 0.5, 0.8)):
            target = Path(folder) / f"frame_{index}.jpg"
            probe = subprocess.run(
                ["ffprobe", "-v", "error", "-show_entries", "format=duration",
                 "-of", "default=noprint_wrappers=1:nokey=1", str(video_path)],
                capture_output=True, text=True, timeout=20, check=True)
            duration = float(probe.stdout.strip())
            timestamp = max(0.0, duration * fraction)
            subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", str(timestamp),
                "-i", str(video_path), "-frames:v", "1", "-vf", "scale=768:-2",
                "-q:v", "4", "-y", str(target)], capture_output=True, text=True, timeout=45, check=True)
            if not target.is_file():
                raise SemanticQualityError("Could not extract representative frames for semantic review.")
            with Image.open(target) as image:
                image = image.convert("RGB")
                image.thumbnail((768, 768))
                import io
                buffer = io.BytesIO()
                image.save(buffer, format="JPEG", quality=78, optimize=True)
                paths.append("data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"))
        return paths


def review_semantic_quality(video_path: Path, shot: dict) -> dict:
    if not settings.quality_vision_enabled:
        return {"status": "disabled", "reason": "Set HIFIELD_QUALITY_VISION_ENABLED=true to enable the optional vision-model review."}
    if not settings.api_key or not settings.vision_model:
        return {"status": "unavailable", "reason": "Configure HIFIELD_API_KEY and HIFIELD_VISION_MODEL."}
    try:
        frames = _extract_keyframes(video_path, settings.ffmpeg_path)
    except Exception as exc:
        return {"status": "unavailable", "reason": f"Could not prepare semantic frames: {str(exc)[:200]}"}
    context = {key: shot.get(key) for key in
        ("shot_id", "description", "action", "prompt", "camera", "lighting", "characters", "location")
        if shot.get(key) is not None}
    prompt = (
        "Perform a cautious visual quality review of three chronological frames from one generated film shot. "
        "Production context (may be incomplete): " + json.dumps(context, ensure_ascii=False)[:5000] + ". "
        "Inspect only visible evidence. Look for malformed anatomy (hands, faces, limbs), duplicated or "
        "disappearing objects, inconsistent props/costumes, geometry/deformation artifacts, impossible "
        "occlusions, text/watermark artifacts, subject framing and composition, and mismatch with the "
        "provided scene/action context. Do not assume an anomaly from one unusual perspective, motion blur, "
        "occlusion, stylized design, lighting, or a single ambiguous frame. Distinguish uncertain observations. "
        "Never identify real people. Return JSON with scene_match (true/false/null), confidence 0-100, "
        "summary, composition_notes array, and findings array. Each finding: severity info/warning only, "
        "category, description, recommendation, frame_index 0-2, confidence 0-100. Do not use critical severity."
    )
    payload = {"model": settings.vision_model, "temperature": 0.1, "max_tokens": 1200,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": "You are a conservative visual QA reviewer. Return valid JSON only."},
            {"role": "user", "content": [{"type": "text", "text": prompt}] +
                [{"type": "image_url", "image_url": {"url": frame, "detail": "high"}} for frame in frames]}
        ]}
    request = urllib.request.Request(settings.api_base + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": "Bearer " + settings.api_key, "Content-Type": "application/json"},
        method="POST")
    try:
        with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        parsed = json.loads(result["choices"][0]["message"]["content"])
        normalized = normalize_semantic_result(parsed)
        usage = result.get("usage") or {}
        normalized["usage"] = {"prompt_tokens": int(usage.get("prompt_tokens", 0) or 0),
                               "completion_tokens": int(usage.get("completion_tokens", 0) or 0)}
        return normalized
    except urllib.error.HTTPError as exc:
        return {"status": "unavailable", "reason": f"Vision provider HTTP {exc.code}; deterministic review remains available."}
    except (urllib.error.URLError, TimeoutError):
        return {"status": "unavailable", "reason": "Vision provider could not be reached; deterministic review remains available."}
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError, SemanticQualityError) as exc:
        return {"status": "unavailable", "reason": f"Invalid semantic review response: {str(exc)[:240]}"}
