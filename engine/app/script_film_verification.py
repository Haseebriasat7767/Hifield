"""Compare screenplay requirements with sampled generated footage.

Visual conclusions are model-assisted and advisory. Dialogue is checked against
audio transcribed from each shot when an audio stream and transcription provider
are available; generated dialogue text alone is never treated as proof.
"""
from __future__ import annotations

import difflib
import json
import re
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import Callable

from .config import settings
from .semantic_consistency import _image_data_url
from .video_continuity import _video_path
from .audio_alignment import transcribe_word_timestamps, AudioAlignmentError


def _clean_list(value, limit=30):
    if not isinstance(value, list):
        return []
    return [str(item).strip()[:500] for item in value[:limit] if str(item).strip()]


def _safe_intentions(value):
    if not isinstance(value, dict):
        return {}
    return {str(key)[:120]: str(item)[:500] for key, item in list(value.items())[:20]}


def _safe_dialogue(value):
    if not isinstance(value, list):
        return []
    clean = []
    for item in value[:20]:
        if isinstance(item, dict) and str(item.get("text", "")).strip():
            clean.append({"character": str(item.get("character", ""))[:120],
                          "text": str(item.get("text", "")).strip()[:1000]})
    return clean


def _normal(value):
    return " ".join(str(value or "").lower().split())


def _dialogue_similarity(expected: str, actual: str) -> float:
    a = re.findall(r"\w+", str(expected or "").lower())
    b = re.findall(r"\w+", str(actual or "").lower())
    if not a or not b:
        return 0.0
    return round(difflib.SequenceMatcher(None, a, b).ratio(), 3)


def _transcribe_video_audio(video_url: str) -> dict:
    source = _video_path(video_url)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for dialogue verification.")
    audio_root = (Path(__file__).resolve().parent.parent / settings.media_dir / "audio").resolve()
    audio_root.mkdir(parents=True, exist_ok=True)
    target = audio_root / (uuid.uuid4().hex + ".mp3")
    try:
        completed = subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
             "-vn", "-ac", "1", "-ar", "16000", "-b:a", "96k", str(target)],
            capture_output=True, text=True, timeout=90,
        )
        if completed.returncode != 0 or not target.is_file() or target.stat().st_size < 512:
            raise RuntimeError("No usable audio stream was found in this shot.")
        return transcribe_word_timestamps("/media/audio/" + target.name)
    finally:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass


def _visual_compare(shot: dict, scene: dict, frame_urls: list[str]) -> dict:
    if not settings.api_key or not settings.vision_model:
        raise RuntimeError("Configure HIFIELD_API_KEY and a vision-capable HIFIELD_VISION_MODEL.")
    if not frame_urls:
        raise RuntimeError("No sampled visual frames are available for this shot.")
    required = {
        "screenplay_context": str(scene.get("screenplay_context", ""))[:1600],
        "scene_description": scene.get("description", ""),
        "required_actions": _clean_list(scene.get("required_actions")),
        "required_characters": _clean_list(scene.get("required_characters")),
        "character_intentions": _safe_intentions(scene.get("character_intentions")),
        "shot_action": shot.get("action", ""),
        "shot_dialogue_direction": shot.get("dialogue_sync", ""),
    }
    prompt = (
        "You are verifying a film shot against its supplied screenplay requirements. "
        "Inspect only what is visible in these chronological sampled frames. Never assume an action "
        "occurred between samples. Return JSON only with keys: action_status (supported|partial|not_evident|uncertain), "
        "action_evidence (short string), character_checks (array of {name,status,visual_evidence}, status visible|not_evident|uncertain), "
        "intention_alignment (aligned|partly_aligned|conflict|uncertain), intention_evidence (short string), "
        "story_deviation (none|possible|clear|uncertain), deviation_detail (short string), "
        "targeted_replacement (short actionable shot direction or empty), confidence (0-100), uncertainty (short string). "
        "Absence in sparse frames is not proof of absence; use uncertain when occluded, off-screen or unsampled. Do not label a scene-cast character absent unless the shot-level direction requires them to be visible. "
        "Do not infer dialogue from images. Requirements: " + json.dumps(required, ensure_ascii=False) +
        ". Chronological frames follow."
    )
    content = [{"type": "text", "text": prompt}]
    for index, url in enumerate(frame_urls[:5]):
        content.extend([
            {"type": "text", "text": f"Frame {index + 1} in chronological order."},
            {"type": "image_url", "image_url": {"url": _image_data_url(url), "detail": "high"}},
        ])
    payload = {"model": settings.vision_model, "messages": [
        {"role": "system", "content": "Be conservative, evidence-based and explicit about uncertainty. Return valid JSON only."},
        {"role": "user", "content": content}],
        "temperature": 0.1, "max_tokens": 850, "response_format": {"type": "json_object"}}
    import urllib.request
    req = urllib.request.Request(
        f"{settings.api_base}/chat/completions", data=json.dumps(payload).encode(),
        headers={"Authorization": "Bearer " + settings.api_key, "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=settings.request_timeout) as response:
        raw = json.loads(response.read().decode())
    result = json.loads(raw["choices"][0]["message"]["content"])
    return {
        "action_status": result.get("action_status", "uncertain"),
        "action_evidence": str(result.get("action_evidence", ""))[:700],
        "character_checks": result.get("character_checks", [])[:20],
        "intention_alignment": result.get("intention_alignment", "uncertain"),
        "intention_evidence": str(result.get("intention_evidence", ""))[:700],
        "story_deviation": result.get("story_deviation", "uncertain"),
        "deviation_detail": str(result.get("deviation_detail", ""))[:700],
        "targeted_replacement": str(result.get("targeted_replacement", ""))[:1200],
        "confidence": max(0, min(100, int(result.get("confidence", 0) or 0))),
        "uncertainty": str(result.get("uncertainty", ""))[:700],
    }


def _dialogue_check(expected_lines: list[dict], transcripts: list[dict | None] | dict | None, error: str | None) -> dict:
    if not expected_lines:
        return {"status": "not_specified", "expected_lines": [], "transcript": None, "comparisons": []}
    if transcripts is None:
        transcripts = [None] * len(expected_lines)
    elif isinstance(transcripts, dict):
        transcripts = [transcripts] * len(expected_lines)
    comparisons = []
    transcript_texts = []
    for index, line in enumerate(expected_lines):
        transcript = transcripts[index] if index < len(transcripts) else None
        expected = str(line.get("text", "")).strip()
        if transcript is None:
            comparisons.append({
                "character": str(line.get("character", ""))[:120],
                "expected": expected[:1000], "transcribed": "",
                "similarity": None, "status": "unverified",
            })
            continue
        actual = str(transcript.get("text", "")).strip()
        if actual:
            transcript_texts.append(actual)
        similarity = _dialogue_similarity(expected, actual)
        status = "match" if similarity >= 0.82 else "partial" if similarity >= 0.55 else "mismatch"
        comparisons.append({
            "character": str(line.get("character", ""))[:120],
            "expected": expected[:1000], "transcribed": actual[:1500],
            "similarity": similarity, "status": status,
            "language": transcript.get("language"),
        })
    statuses = [x["status"] for x in comparisons]
    overall = "mismatch" if "mismatch" in statuses else "partial" if "partial" in statuses else "unverified" if "unverified" in statuses else "match"
    return {"status": overall, "expected_lines": expected_lines,
            "transcript": " / ".join(transcript_texts)[:2000] if transcript_texts else None,
            "comparisons": comparisons,
            "note": "Transcript similarity is advisory. ASR may omit words or mishear names; speaker attribution is not verified. " + str(error or "")[:300]}


def build_script_verification_report(
    director_report: dict,
    semantic_report: dict,
    screenplay_text: str,
    scene_requirements: list[dict],
    dialogue_assets: list[dict] | None = None,
    visual_analyzer: Callable | None = None,
    transcriber: Callable | None = None,
    asset_transcriber: Callable | None = None,
    include_audio_transcription: bool = True,
) -> dict:
    shots = director_report.get("shot_sequence") or []
    if not shots:
        raise ValueError("A completed director shot sequence is required.")
    if semantic_report.get("status") == "stale":
        raise ValueError("The cinematic visual review is stale.")
    if len(shots) > 20:
        raise ValueError("Script verification is limited to 20 shots per review.")
    if not str(screenplay_text or "").strip() and not scene_requirements:
        raise ValueError("Supply the original screenplay text or at least one scene requirement.")
    scene_by_id = {str(x.get("scene_id")): x for x in scene_requirements if x.get("scene_id")}
    visual_by_id = {str(x.get("shot_id")): x for x in semantic_report.get("shot_analyses", [])}
    assets = [x for x in (dialogue_assets or []) if x.get("kind") in (None, "dialogue") or x.get("role") == "dialogue"]
    scene_shot_counts = {}
    for item in shots:
        key = str(item.get("scene_id") or "")
        scene_shot_counts[key] = scene_shot_counts.get(key, 0) + 1
    analyzer = visual_analyzer or _visual_compare
    audio_reader = transcriber or _transcribe_video_audio
    asset_reader = asset_transcriber or transcribe_word_timestamps
    results, findings, replacements = [], [], []
    timeline_cursor = 0.0
    for shot in shots:
        sid = str(shot.get("shot_id") or "")
        scene_id = str(shot.get("scene_id") or "")
        scene = scene_by_id.get(scene_id, {})
        if screenplay_text and not scene.get("screenplay_context"):
            scene = {**scene, "screenplay_context": screenplay_text[:1600]}
        shot_req = next((x for x in (scene.get("shot_requirements") or []) if isinstance(x, dict) and str(x.get("shot_id")) == sid), {})
        if not shot_req and scene_shot_counts.get(scene_id) == 1 and scene.get("expected_dialogue"):
            shot_req = {"expected_dialogue": scene.get("expected_dialogue")}
        effective_scene = {**scene, **shot_req}
        visual = visual_by_id.get(sid, {})
        shot_start = float(shot.get("timeline_start_seconds", timeline_cursor) or 0)
        shot_end = shot_start + max(0.0, float(shot.get("duration_seconds", 0) or 0))
        timeline_cursor = max(timeline_cursor, shot_end)
        expected_dialogue = []
        for item in assets:
            try:
                start = float(item.get("start", 0) or 0)
                duration = float(item.get("duration", 0) or 0)
            except (TypeError, ValueError):
                continue
            if duration and start < shot_end and start + duration > shot_start and item.get("text"):
                expected_dialogue.append({"character": item.get("character", ""), "text": item["text"], "audio_url": item.get("url")})
        for line in _safe_dialogue(effective_scene.get("expected_dialogue")):
            expected_dialogue.append(line)
        try:
            visual_result = analyzer(shot, effective_scene, visual.get("frame_urls") or [])
        except Exception as exc:
            visual_result = {"status": "unavailable", "error": str(exc)[:500],
                             "action_status": "uncertain", "character_checks": [],
                             "intention_alignment": "uncertain", "story_deviation": "uncertain",
                             "targeted_replacement": "", "confidence": 0}
        transcripts, transcript_errors = [], []
        video_transcript, video_transcript_error = None, None
        if expected_dialogue and include_audio_transcription:
            for line in expected_dialogue:
                try:
                    if line.get("audio_url"):
                        transcripts.append(asset_reader(line["audio_url"]))
                    else:
                        if video_transcript is None and video_transcript_error is None:
                            video_transcript = audio_reader(shot.get("video_url", ""))
                        transcripts.append(video_transcript)
                except Exception as exc:
                    transcripts.append(None)
                    transcript_errors.append(str(exc)[:300])
                    if not line.get("audio_url"):
                        video_transcript_error = str(exc)[:500]
        else:
            transcripts = None
        dialogue_result = _dialogue_check(expected_dialogue, transcripts,
            "; ".join(transcript_errors) if transcript_errors else video_transcript_error)
        action_status = visual_result.get("action_status", "uncertain")
        if action_status in {"partial", "not_evident"}:
            findings.append({"code": "required_action_gap", "severity": "warning" if action_status == "partial" else "review",
                "shot_id": sid, "scene_id": scene_id, "detail": visual_result.get("action_evidence", ""),
                "recommendation": visual_result.get("targeted_replacement") or "Review the shot against the required action and add a focused insert or replacement only if confirmed."})
        for check in visual_result.get("character_checks", []):
            if isinstance(check, dict) and check.get("status") == "not_evident":
                findings.append({"code": "character_not_evident", "severity": "review", "shot_id": sid,
                    "scene_id": scene_id, "character": str(check.get("name", ""))[:120],
                    "detail": str(check.get("visual_evidence", ""))[:500],
                    "recommendation": "Confirm whether the character should be on-screen in this shot; if so, add a character-revealing insert or replacement."})
        if visual_result.get("story_deviation") in {"possible", "clear"}:
            findings.append({"code": "story_deviation", "severity": "warning" if visual_result.get("story_deviation") == "possible" else "review",
                "shot_id": sid, "scene_id": scene_id, "detail": visual_result.get("deviation_detail", ""),
                "recommendation": visual_result.get("targeted_replacement") or "Review this shot against the screenplay before deciding whether a replacement is needed."})
        if visual_result.get("intention_alignment") in {"partly_aligned", "conflict"}:
            findings.append({"code": "character_intention_deviation", "severity": "warning",
                "shot_id": sid, "scene_id": scene_id, "detail": visual_result.get("intention_evidence", ""),
                "recommendation": visual_result.get("targeted_replacement") or "Review performance direction and blocking against the character's stated intention."})
        if dialogue_result["status"] in {"partial", "mismatch"}:
            findings.append({"code": "dialogue_deviation", "severity": "warning", "shot_id": sid,
                "scene_id": scene_id, "detail": "Transcribed shot audio differs from the expected dialogue text.",
                "recommendation": "Check the source audio and edit. Re-record or replace only the affected dialogue/shot if the transcript mismatch is confirmed."})
        replacement = visual_result.get("targeted_replacement", "")
        character_gap = any(isinstance(check, dict) and check.get("status") == "not_evident" for check in visual_result.get("character_checks", []))
        if replacement and (action_status in {"partial", "not_evident"} or character_gap or visual_result.get("story_deviation") in {"possible", "clear"} or visual_result.get("intention_alignment") in {"partly_aligned", "conflict"}):
            replacements.append({"shot_id": sid, "scene_id": scene_id, "priority": "high" if action_status == "not_evident" or visual_result.get("story_deviation") == "clear" or character_gap else "normal",
                "reason": visual_result.get("deviation_detail") or visual_result.get("action_evidence") or visual_result.get("intention_evidence") or "Required character coverage is not evident in sampled frames.",
                "replacement_direction": replacement, "human_approval_required": True})
        results.append({
            "shot_id": sid, "scene_id": scene_id,
            "script_requirements": {"scene_description": str(effective_scene.get("description", ""))[:1200],
                "required_actions": _clean_list(effective_scene.get("required_actions")),
                "required_characters": _clean_list(effective_scene.get("required_characters")),
                "character_intentions": _safe_intentions(effective_scene.get("character_intentions"))},
            "visual_verification": visual_result, "dialogue_verification": dialogue_result,
        })
    return {
        "status": "awaiting_human_script_review", "review_type": "intelligent_script_to_film_verification",
        "screenplay_text_supplied": bool(str(screenplay_text or "").strip()),
        "screenplay_excerpt": str(screenplay_text or "")[:3000],
        "scenes_with_requirements": len(scene_by_id), "shots_reviewed": len(results),
        "findings_count": len(findings), "findings": findings, "shot_verifications": results,
        "targeted_replacement_shots": replacements,
        "summary": f"Compared screenplay requirements against {len(results)} generated shots; {len(findings)} items need human review and {len(replacements)} targeted replacement briefs were suggested.",
        "limitations": [
            "Visual verification uses sparse frames and model interpretation; a character or action not seen in samples is not proof it is absent.",
            "Use shot_requirements for per-shot actions, required visible characters, intentions and dialogue. Scene cast lists alone do not imply that every character appears in every shot.",
            "Dialogue ASR compares transcript text, not speaker identity. Speech recognition can mishear words, and overlapping dialogue/music can reduce accuracy.",
            "If dialogue audio transcription is unavailable, dialogue is marked unverified rather than assumed correct.",
            "Character intention alignment is an interpretation of visible behavior, not a reliable measurement of internal mental state.",
            "All findings and replacement directions are advisory; no footage, screenplay, EDL or approved cut is changed automatically.",
        ],
    }
