"""Motion-aware, sampled temporal continuity analysis.

This evaluates ordered frame sequences for coarse trajectory and scene continuity.
It is a probabilistic editorial aid, not full optical-flow tracking.
"""
import json
import shutil
import subprocess
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from .config import settings
from .semantic_consistency import _image_data_url
from .video_continuity import _video_path, _duration

def evaluate_temporal_continuity(video_url: str, profiles: list[dict]) -> dict:
    path = _video_path(video_url)
    duration = _duration(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise ValueError("FFmpeg is required for temporal continuity analysis.")
    run_id = uuid.uuid4().hex
    folder = (Path(__file__).resolve().parent.parent / settings.media_dir / "continuity_frames" / ("temporal_" + run_id)).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    times = sorted(set(round(duration * fraction, 2) for fraction in (0.08, 0.29, 0.50, 0.71, 0.92)))
    frame_urls = []
    for index, timestamp in enumerate(times):
        target = folder / f"temporal_{index:02d}.jpg"
        try:
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(timestamp), "-i", str(path), "-frames:v", "1", "-vf", "scale=768:768:force_original_aspect_ratio=decrease", str(target)], capture_output=True, text=True, timeout=45, check=True)
        except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
            raise ValueError("Could not extract ordered frames for temporal continuity analysis.") from exc
        frame_urls.append("/media/continuity_frames/temporal_" + run_id + "/" + target.name)

    results = []
    for profile in [p for p in profiles if p.get("status") == "active"][:4]:
        if not settings.api_key or not settings.vision_model:
            results.append({"profile_id": profile["profile_id"], "entity_name": profile["name"], "status": "unavailable", "error": "Configure HIFIELD_API_KEY and a vision-capable HIFIELD_VISION_MODEL."})
            continue
        content = [{
            "type": "text",
            "text": (
                "Analyze this ordered video sequence for film continuity. IMAGE 1 is the approved canonical identity reference. "
                "Remaining images are chronological samples from one clip. "
                f"Entity: {profile['name']}. Description: {profile.get('description','')}. Attributes: {json.dumps(profile.get('visual_attributes',{}),ensure_ascii=False)}. "
                f"Sample timestamps in order: {times}. Assess identity persistence, screen-position trajectory and movement direction, "
                "abrupt jumps, costume/prop state, scene geography, and whether differences are explained by camera movement, reframing, cuts, "
                "occlusion or lighting. Do not assume a fixed camera. Do not call legitimate pans, zooms, cuts or lighting changes continuity errors. "
                "If a cut makes motion comparison invalid, say so and lower confidence. Do not infer exact motion between sparse samples. "
                "Return JSON only: identity_continuity (true/false/null), motion_continuity (true/false/null), "
                "position_sequence (array), costume_or_prop_changes (array), scene_geography_changes (array), "
                "camera_explanations (array), potential_discontinuities (array), confidence (0-100), rationale (short string)."
            )
        }, {"type": "image_url", "image_url": {"url": _image_data_url(profile["reference_image_url"]), "detail": "high"}}]
        for timestamp, frame_url in zip(times, frame_urls):
            content.append({"type": "text", "text": f"Chronological frame at {timestamp:.2f} seconds"})
            content.append({"type": "image_url", "image_url": {"url": _image_data_url(frame_url), "detail": "high"}})
        payload = {
            "model": settings.vision_model,
            "messages": [
                {"role": "system", "content": "Analyze temporal visual continuity conservatively. Return valid JSON only."},
                {"role": "user", "content": content}
            ],
            "temperature": 0.1, "max_tokens": 1100,
            "response_format": {"type": "json_object"}
        }
        request = urllib.request.Request(
            f"{settings.api_base}/chat/completions", data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"}, method="POST"
        )
        try:
            with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
                data = json.loads(response.read().decode("utf-8"))
            parsed = json.loads(data["choices"][0]["message"]["content"])
            confidence = max(0, min(100, float(parsed.get("confidence", 0))))
            issues = parsed.get("potential_discontinuities", [])
            results.append({
                "profile_id": profile["profile_id"], "entity_name": profile["name"],
                "status": "review_required" if issues and confidence >= 60 else "screened",
                "identity_continuity": parsed.get("identity_continuity"),
                "motion_continuity": parsed.get("motion_continuity"),
                "confidence": round(confidence, 1),
                "position_sequence": parsed.get("position_sequence", [])[:8],
                "costume_or_prop_changes": parsed.get("costume_or_prop_changes", [])[:8],
                "scene_geography_changes": parsed.get("scene_geography_changes", [])[:8],
                "camera_explanations": parsed.get("camera_explanations", [])[:8],
                "potential_discontinuities": issues[:8],
                "rationale": str(parsed.get("rationale", ""))[:1200]
            })
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:700]
            results.append({"profile_id": profile["profile_id"], "entity_name": profile["name"], "status": "error", "error": f"Vision provider HTTP {exc.code}: {detail}"})
        except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
            results.append({"profile_id": profile["profile_id"], "entity_name": profile["name"], "status": "error", "error": f"Temporal evaluation failed: {exc}"})
    return {
        "analysis_id": run_id, "video_url": video_url, "duration_seconds": round(duration, 2),
        "sample_timestamps_seconds": times, "frames_analyzed": len(frame_urls),
        "profiles_analyzed": len(results), "results": results,
        "overall_status": "review_required" if any(x.get("status") == "review_required" for x in results) else "screened",
        "limitations": [
            "This is sampled-frame vision reasoning, not dense optical-flow tracking or frame-by-frame object tracking.",
            "Fast actions and changes between sampled frames can be missed.",
            "Camera movement, edits and occlusion can make trajectory interpretation ambiguous.",
            "Vision-model judgments are probabilistic; human review is required."
        ]
    }
