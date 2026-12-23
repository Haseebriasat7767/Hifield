"""Multi-frame cinematic intelligence and advisory shot ranking.

Uses sparse ordered frames per shot. It is not dense action recognition, emotion
diagnosis, or an automatic editor; all rankings remain human-reviewed.
"""
from __future__ import annotations
import json, shutil, subprocess, urllib.request, urllib.error, uuid
from pathlib import Path
from .config import settings
from .semantic_consistency import _image_data_url
from .video_continuity import _video_path, _duration

SAMPLE_FRACTIONS = (0.10, 0.30, 0.50, 0.70, 0.90)


def rank_cinematic_shots(analyses: list[dict]) -> list[dict]:
    """Rank usable shots from bounded editorial signals; preserve ties deterministically."""
    ranked = []
    for item in analyses:
        if item.get("status") == "error":
            continue
        alignment = _score(item.get("metadata_alignment"))
        readability = _score(item.get("readability"))
        composition = _score(item.get("composition_clarity"))
        continuity = _score(item.get("temporal_coherence"))
        score = round(alignment * .40 + readability * .30 + composition * .15 + continuity * .15, 1)
        ranked.append({
            "shot_id": item.get("shot_id"), "scene_id": item.get("scene_id"),
            "cinematic_score": score,
            "score_components": {"metadata_alignment": alignment, "readability": readability,
                                 "composition_clarity": composition, "temporal_coherence": continuity},
            "reason": "Weighted advisory score from planned-shot alignment, visual readability, composition clarity and sampled temporal coherence.",
            "human_review_required": True,
        })
    ranked.sort(key=lambda x: (-x["cinematic_score"], str(x.get("shot_id") or "")))
    for index, item in enumerate(ranked, 1):
        item["rank"] = index
        item["selection"] = "shortlist" if index <= max(1, (len(ranked) + 2) // 3) else "consider"
    return ranked


def _score(value) -> float:
    try:
        return round(max(0.0, min(100.0, float(value))))
    except (TypeError, ValueError):
        return 0.0


def _prompt(shot: dict, timestamps: list[float]) -> str:
    metadata = {k: shot.get(k) for k in
                ("shot_id", "scene_id", "action", "shot_size", "camera_angle", "camera_movement", "dialogue_sync")}
    return (
        "You are a cautious cinematic editor reviewing an ordered set of five sampled frames from one film shot. "
        "The images are chronological; timestamps in seconds: " + json.dumps(timestamps) +
        ". Planned shot metadata: " + json.dumps(metadata, ensure_ascii=False) +
        ". Analyze visible evidence across the sequence, not imagined events. Return JSON only with: "
        "visible_subjects (array), visible_action (short string), movement_progression (short string), "
        "character_object_persistence (short string), composition (short string), lighting_and_color (short string), "
        "visual_tone (short string), possible_story_function (short string), metadata_alignment (0-100), "
        "readability (0-100), composition_clarity (0-100), temporal_coherence (0-100), "
        "continuity_observations (array), concerns (array), uncertainty (short string). "
        "Do not infer precise emotion from faces or events between samples. Account for intentional camera movement, "
        "cuts, occlusion, perspective, exposure and lighting. If evidence is insufficient, say unknown and lower scores."
    )


def analyze_shot_frames(video_url: str, shot: dict, index: int) -> dict:
    if not settings.api_key or not settings.vision_model:
        raise RuntimeError("Configure HIFIELD_API_KEY and a vision-capable HIFIELD_VISION_MODEL.")
    path = _video_path(video_url)
    duration = _duration(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for cinematic intelligence analysis.")
    timestamps = sorted(set(round(min(max(duration * fraction, 0), max(duration - 0.04, 0)), 3)
                             for fraction in SAMPLE_FRACTIONS))
    run_id = uuid.uuid4().hex
    folder = (Path(__file__).resolve().parent.parent / settings.media_dir / "cinematic_frames" / run_id).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    frame_urls, image_parts = [], []
    try:
        for frame_index, timestamp in enumerate(timestamps):
            target = folder / f"frame_{frame_index:02d}.jpg"
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", str(timestamp),
                            "-i", str(path), "-frames:v", "1",
                            "-vf", "scale=1024:1024:force_original_aspect_ratio=decrease", str(target)],
                           capture_output=True, text=True, timeout=45, check=True)
            frame_url = "/media/cinematic_frames/" + run_id + "/" + target.name
            frame_urls.append(frame_url)
            image_parts.extend([
                {"type": "text", "text": f"Chronological frame {frame_index + 1}, timestamp {timestamp:.3f}s"},
                {"type": "image_url", "image_url": {"url": _image_data_url(frame_url), "detail": "high"}},
            ])
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Could not extract ordered frames for shot {shot.get('shot_id')}.") from exc

    payload = {"model": settings.vision_model, "messages": [
        {"role": "system", "content": "Analyze sampled cinematic sequences conservatively. Return valid JSON only."},
        {"role": "user", "content": [{"type": "text", "text": _prompt(shot, timestamps)}, *image_parts]}],
        "temperature": 0.1, "max_tokens": 900, "response_format": {"type": "json_object"}}
    req = urllib.request.Request(f"{settings.api_base}/chat/completions", data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + settings.api_key, "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=settings.request_timeout) as response:
            raw = json.loads(response.read().decode())
        result = json.loads(raw["choices"][0]["message"]["content"])
        return {
            "shot_id": shot.get("shot_id"), "scene_id": shot.get("scene_id"),
            "sample_timestamps_seconds": timestamps, "frame_urls": frame_urls,
            "visible_subjects": result.get("visible_subjects", [])[:8],
            "visible_action": str(result.get("visible_action", ""))[:500],
            "movement_progression": str(result.get("movement_progression", ""))[:500],
            "character_object_persistence": str(result.get("character_object_persistence", ""))[:500],
            "composition": str(result.get("composition", ""))[:500],
            "lighting_and_color": str(result.get("lighting_and_color", ""))[:500],
            "visual_tone": str(result.get("visual_tone", ""))[:300],
            "possible_story_function": str(result.get("possible_story_function", ""))[:400],
            "metadata_alignment": _score(result.get("metadata_alignment")),
            "readability": _score(result.get("readability")),
            "composition_clarity": _score(result.get("composition_clarity")),
            "temporal_coherence": _score(result.get("temporal_coherence")),
            "continuity_observations": result.get("continuity_observations", [])[:8],
            "concerns": result.get("concerns", [])[:8],
            "uncertainty": str(result.get("uncertainty", ""))[:500],
            "status": "review_required" if result.get("concerns") else "screened",
        }
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Vision provider returned HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}") from exc
    except (urllib.error.URLError, TimeoutError, KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Cinematic shot analysis failed: {exc}") from exc


def build_film_semantic_report(shots: list[dict], max_shots: int = 20) -> dict:
    if not shots:
        raise ValueError("No completed shots are available for cinematic analysis.")
    if len(shots) > max_shots:
        raise ValueError(f"Cinematic analysis is limited to {max_shots} shots per review.")
    results = []
    for index, shot in enumerate(shots):
        try:
            results.append(analyze_shot_frames(shot["video_url"], shot, index))
        except Exception as exc:
            results.append({"shot_id": shot.get("shot_id"), "scene_id": shot.get("scene_id"),
                            "status": "error", "error": str(exc)[:700]})
    successful = [x for x in results if x.get("status") != "error"]
    scene_groups = {}
    for item in successful:
        scene_groups.setdefault(str(item.get("scene_id") or "unassigned"), []).append(item)
    scenes = []
    for scene_id, items in scene_groups.items():
        scenes.append({
            "scene_id": scene_id, "shot_ids": [x.get("shot_id") for x in items],
            "visual_tone_sequence": [x["visual_tone"] for x in items if x.get("visual_tone")],
            "movement_progression": [x["movement_progression"] for x in items if x.get("movement_progression")],
            "average_metadata_alignment": round(sum(x["metadata_alignment"] for x in items) / len(items), 1),
            "average_readability": round(sum(x["readability"] for x in items) / len(items), 1),
        })
    concerns = [{"shot_id": x.get("shot_id"), "concern": c} for x in successful for c in x.get("concerns", [])]
    rankings = rank_cinematic_shots(results)
    return {
        "status": "review_required" if concerns or any(x.get("status") == "error" for x in results) else "screened",
        "analysis_type": "multi_frame_cinematic_intelligence",
        "shots_requested": len(shots), "shots_analyzed": len(successful),
        "shots_failed": len(shots) - len(successful), "frames_per_shot": len(SAMPLE_FRACTIONS),
        "scenes_analyzed": len(scenes), "scene_summaries": scenes,
        "shot_analyses": results, "best_shot_rankings": rankings,
        "film_concerns": concerns,
        "limitations": [
            "Five sparse frames per shot are sampled; fast actions and events between samples can be missed.",
            "Character/object persistence is visual reasoning, not a persistent identity tracker; use dedicated tracking and re-identification reports for that workflow.",
            "Emotional progression is not inferred as objective truth; visual tone and story function are subjective model interpretations.",
            "Ranking is advisory and based on four weighted signals; it does not replace editorial judgement or automatically alter the EDL.",
            "No source video or approved cut is modified.",
        ],
    }
