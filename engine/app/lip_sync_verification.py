"""Visual lip-sync verification using sparse, ordered face/mouth observations.

The vision model reports visible mouth configuration; timing scores are advisory and
must not be interpreted as phoneme-level or speaker-identity verification.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import uuid
import urllib.request
from pathlib import Path
from typing import Any

from .config import settings
from .semantic_consistency import _image_data_url
from .video_continuity import _video_path, _duration


def score_lip_sync_observations(
    shot_id: str, observations: list[dict[str, Any]], words: list[dict[str, Any]],
    tolerance_seconds: float = 0.22,
) -> dict[str, Any]:
    if not 0.05 <= float(tolerance_seconds) <= 1.0:
        raise ValueError("Lip-sync tolerance must be between 0.05 and 1 second.")
    if len(observations) > 240 or len(words) > 2000:
        raise ValueError("Lip-sync evidence exceeds supported limits.")
    frames = []
    for item in observations:
        t = float(item.get("time_seconds", 0))
        aperture = item.get("mouth_aperture")
        if not math.isfinite(t) or t < 0:
            raise ValueError("Frame timestamps must be finite and non-negative.")
        if aperture is not None:
            aperture = max(0.0, min(1.0, float(aperture)))
        frames.append({"time_seconds": round(t, 3), "mouth_aperture": aperture,
                       "face_visible": bool(item.get("face_visible", False)),
                       "confidence": max(0.0, min(1.0, float(item.get("confidence", 0))))})
    frames.sort(key=lambda x: x["time_seconds"])
    if any(frames[i]["time_seconds"] == frames[i-1]["time_seconds"] for i in range(1, len(frames))):
        raise ValueError("Frame timestamps must be unique.")
    active_words = []
    for word in words:
        start, end = float(word.get("start", 0)), float(word.get("end", 0))
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            continue
        active_words.append({"word": str(word.get("word", ""))[:80],
                             "start": start, "end": end})
    active_words.sort(key=lambda x: x["start"])
    visible = [x for x in frames if x["face_visible"] and x["mouth_aperture"] is not None]
    if len(visible) < 3 or not active_words:
        return {"format": "hifield_visual_lip_sync_v1", "shot_id": shot_id,
                "status": "insufficient_evidence", "score": None, "sample_count": len(frames),
                "face_visible_samples": len(visible), "word_count": len(active_words),
                "findings": ["Insufficient visible face samples or timed dialogue to score lip synchronization."],
                "human_review_required": True}
    transitions = []
    for previous, current in zip(visible, visible[1:]):
        dt = current["time_seconds"] - previous["time_seconds"]
        if dt <= 0.8 and abs(current["mouth_aperture"] - previous["mouth_aperture"]) >= 0.18:
            transitions.append({"time_seconds": current["time_seconds"],
                                "delta": current["mouth_aperture"] - previous["mouth_aperture"]})
    def speech_at(t: float) -> bool:
        return any(w["start"] - tolerance_seconds <= t <= w["end"] + tolerance_seconds for w in active_words)
    speech_transitions = [x for x in transitions if speech_at(x["time_seconds"])]
    silence_transitions = [x for x in transitions if not speech_at(x["time_seconds"])]
    coverage = len(speech_transitions) / max(1, len(transitions))
    speech_sample_count = sum(1 for x in visible if speech_at(x["time_seconds"]))
    closed_during_speech = sum(1 for x in visible if speech_at(x["time_seconds"]) and x["mouth_aperture"] < 0.12)
    closed_ratio = closed_during_speech / max(1, speech_sample_count)
    score = max(0.0, min(100.0, 100 * (0.65 * coverage + 0.35 * (1 - closed_ratio))))
    findings = []
    if not transitions:
        findings.append("No clear mouth-aperture changes were detected; the face may be static, occluded, too small, or the performance may be subtle.")
    elif coverage < 0.45:
        findings.append("Many visible mouth changes fall outside the timed dialogue windows; inspect for timing drift or non-dialogue mouth movement.")
    if speech_sample_count and closed_ratio > 0.55:
        findings.append("The mouth appears closed in many sampled frames during timed speech.")
    if silence_transitions and len(silence_transitions) > len(speech_transitions):
        findings.append("Mouth movement is more frequent outside the supplied dialogue windows.")
    if not findings:
        findings.append("Sampled mouth movement broadly overlaps the supplied dialogue timing.")
    return {"format": "hifield_visual_lip_sync_v1", "shot_id": shot_id,
            "status": "review_required", "score": round(score, 1),
            "sample_count": len(frames), "face_visible_samples": len(visible),
            "speech_samples": speech_sample_count, "mouth_transitions": len(transitions),
            "transitions_during_speech": len(speech_transitions),
            "transitions_outside_speech": len(silence_transitions),
            "closed_mouth_during_speech_ratio": round(closed_ratio, 3),
            "findings": findings, "observations": frames,
            "dialogue_word_count": len(active_words), "tolerance_seconds": tolerance_seconds,
            "human_review_required": True,
            "limitations": ["Sparse vision samples cannot prove phoneme-level articulation or identify the speaker.",
                            "Profile views, occlusion, low resolution, stylized characters and intentional stillness reduce confidence.",
                            "The score is a triage signal, not a release certification."]}


def analyze_lip_sync_video(video_url: str, shot_id: str, words: list[dict[str, Any]],
                           sample_fps: float = 2.0, tolerance_seconds: float = 0.22,
                           character_name: str | None = None) -> dict[str, Any]:
    if not settings.api_key or not settings.vision_model:
        raise RuntimeError("Configure HIFIELD_API_KEY and a vision-capable HIFIELD_VISION_MODEL.")
    if not 0.5 <= sample_fps <= 4.0:
        raise ValueError("Lip-sync sampling must be between 0.5 and 4 frames per second.")
    path = _video_path(video_url)
    duration = _duration(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for visual lip-sync verification.")
    count = min(240, max(3, int(duration * sample_fps) + 1))
    run_id = uuid.uuid4().hex
    folder = (Path(__file__).resolve().parent.parent / settings.media_dir / "lip_sync_frames" / run_id).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    observations = []
    try:
        for index in range(count):
            timestamp = min(index / sample_fps, max(0.0, duration - 0.04))
            target = folder / f"frame_{index:04d}.jpg"
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(timestamp),
                            "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=768:768:force_original_aspect_ratio=decrease", str(target)],
                           capture_output=True, text=True, timeout=45, check=True)
            observations.append({"time_seconds": timestamp, "image_url": "/media/lip_sync_frames/" + run_id + "/" + target.name})
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise RuntimeError("Could not extract video frames for lip-sync verification.") from exc
    parsed = []
    for offset in range(0, len(observations), 8):
        batch = observations[offset:offset+8]
        content = [{"type": "text", "text": "Target speaking character: " + (character_name or "the intended speaker") + ". Focus on this character only; if multiple faces are visible, do not combine their mouth states. For each chronological frame, return JSON object frames: [{time_seconds:number, face_visible:boolean, mouth_aperture:number|null, confidence:number}]. Preserve timestamps exactly. Mouth aperture is 0 (closed) to 1 (wide open). Do not infer speech from the image. Frames: " +
                    json.dumps([{"time_seconds": x["time_seconds"]} for x in batch])}]
        content.extend([{"type": "image_url", "image_url": {"url": _image_data_url(x["image_url"]), "detail": "high"}} for x in batch])
        payload = {"model": settings.vision_model, "messages": [
            {"role": "system", "content": "Measure only visible mouth configuration conservatively. Return JSON."},
            {"role": "user", "content": content}], "temperature": 0.1, "max_tokens": 700,
            "response_format": {"type": "json_object"}}
        request = urllib.request.Request(f"{settings.api_base}/chat/completions",
            data=json.dumps(payload).encode(), headers={"Authorization": "Bearer " + settings.api_key,
            "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
            raw = json.loads(response.read().decode())
        result = json.loads(raw["choices"][0]["message"]["content"])
        parsed.extend(result.get("frames", [])[:len(batch)])
    report = score_lip_sync_observations(shot_id, parsed, words, tolerance_seconds)
    report["analysis_method"] = "vision_model_sparse_mouth_aperture_sampling"
    report["sample_fps"] = sample_fps
    report["frame_urls"] = [x["image_url"] for x in observations]
    return report
