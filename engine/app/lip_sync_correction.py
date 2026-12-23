"""Human-reviewed lip-sync retiming and facial-track correction proposals.

Sparse visual mouth observations are not precise enough to infer an automatic
phoneme offset. This module therefore requires a director-confirmed offset before
creating a retimed acting-track candidate. Original tracks are never mutated.
"""
from __future__ import annotations

import copy
import math
import uuid
from typing import Any


def _finite(value: Any, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be numeric.") from exc
    if not math.isfinite(result):
        raise ValueError(f"{label} must be finite.")
    return result


def _shift_items(items: list[dict[str, Any]], fields: tuple[str, ...], offset: float,
                 duration: float) -> list[dict[str, Any]]:
    shifted = []
    for item in items:
        row = dict(item)
        for field in fields:
            if field in row:
                shifted_value = _finite(row[field], field) + offset
                if field == "time_seconds" and not 0.0 <= shifted_value <= duration:
                    row = None
                    break
                row[field] = round(max(0.0, min(duration, shifted_value)), 5)
        if row is None:
            continue
        if "start" in row and "end" in row and row["end"] <= row["start"]:
            continue
        if "start_seconds" in row and "end_seconds" in row and row["end_seconds"] <= row["start_seconds"]:
            continue
        if "time_seconds" in row and row["time_seconds"] > duration:
            continue
        shifted.append(row)
    return shifted


def build_retimed_acting_candidate(acting_track: dict[str, Any], offset_seconds: float) -> dict[str, Any]:
    """Create a separate preview with time coordinates shifted; never mutate input."""
    offset = _finite(offset_seconds, "offset_seconds")
    if not -1.5 <= offset <= 1.5:
        raise ValueError("Confirmed retiming offset must be between -1.5 and +1.5 seconds.")
    if acting_track.get("format") != "hifield_audio_driven_acting_v1":
        raise ValueError("Unsupported acting-track format.")
    duration = _finite(acting_track.get("duration_seconds", 0), "duration_seconds")
    if duration <= 0 or duration > 1200:
        raise ValueError("Acting-track duration is outside supported limits.")
    candidate = copy.deepcopy(acting_track)
    fps = int(candidate.get("fps", 24))
    if fps not in (12, 24, 30):
        raise ValueError("Acting-track FPS must be 12, 24 or 30.")

    candidate["keyframes"] = _shift_items(candidate.get("keyframes", []), ("time_seconds",), offset, duration)
    for index, frame in enumerate(candidate["keyframes"]):
        frame["frame"] = max(0, int(round(frame["time_seconds"] * fps)))
    candidate["keyframes"].sort(key=lambda item: item["time_seconds"])
    candidate["keyframe_count"] = len(candidate["keyframes"])

    candidate["aligned_words"] = _shift_items(candidate.get("aligned_words", []), ("start", "end"), offset, duration)
    phoneme = candidate.get("phoneme_timeline")
    if isinstance(phoneme, dict):
        phoneme["phonemes"] = _shift_items(phoneme.get("phonemes", []), ("start", "end"), offset, duration)
        phoneme["phoneme_count"] = len(phoneme["phonemes"])
    facial = candidate.get("facial_performance")
    if isinstance(facial, dict):
        facial["keyframes"] = _shift_items(facial.get("keyframes", []), ("time_seconds",), offset, duration)
        for index, frame in enumerate(facial["keyframes"]):
            frame["frame"] = max(0, int(round(frame["time_seconds"] * fps)))
        facial["keyframe_count"] = len(facial["keyframes"])
        facial["beats"] = _shift_items(facial.get("beats", []), ("start_seconds", "end_seconds"), offset, duration)
    candidate["retiming"] = {
        "format": "hifield_lip_sync_retiming_v1",
        "offset_seconds": round(offset, 4),
        "direction": "later" if offset > 0 else ("earlier" if offset < 0 else "unchanged"),
        "source_acting_id": acting_track.get("acting_id"),
        "human_confirmed_offset": True,
        "preview_only": True,
    }
    candidate["acting_id"] = uuid.uuid4().hex
    candidate["correction_parent_id"] = acting_track.get("acting_id")
    candidate["timing_method"] = str(candidate.get("timing_method", "")) + "_human_confirmed_global_retime"
    return candidate


def build_lip_sync_correction_plan(report: dict[str, Any], acting_track: dict[str, Any],
                                   manual_offset_seconds: float | None = None) -> dict[str, Any]:
    if report.get("format") != "hifield_visual_lip_sync_v1":
        raise ValueError("Unsupported visual lip-sync report.")
    if acting_track.get("format") != "hifield_audio_driven_acting_v1":
        raise ValueError("A compatible unified acting track is required.")
    if report.get("dialogue_asset_id") != acting_track.get("dialogue_asset_id"):
        raise ValueError("Lip-sync report and acting track refer to different dialogue assets.")
    if not acting_track.get("aligned_words") or not acting_track.get("keyframes"):
        raise ValueError("A unified acting track with audio-timed words and keyframes is required for retiming.")
    actions = []
    visible = int(report.get("face_visible_samples", 0) or 0)
    score = report.get("score")
    closed_ratio = float(report.get("closed_mouth_during_speech_ratio", 0) or 0)
    insufficient_visual_evidence = report.get("status") == "insufficient_evidence" or visible < 3
    if insufficient_visual_evidence:
        actions.append({
            "action": "replacement_shot_review", "priority": "high",
            "reason": "The intended face is not sufficiently visible to support a safe timing correction.",
            "recommendation": "Review the shot framing or create a targeted replacement shot with the speaking character clearly visible. Submit any replacement through the existing repair workflow.",
            "automatic_edit": False,
        })
    elif score is not None and (float(score) < 55 or closed_ratio > 0.55):
        actions.append({
            "action": "rebuild_facial_track_review", "priority": "high",
            "reason": "The sampled mouth appears static or closed through a substantial part of timed speech.",
            "recommendation": "Regenerate the facial/viseme performance from the saved audio word and estimated phoneme timeline, then inspect it on the actual character rig.",
            "automatic_edit": False,
        })
    if insufficient_visual_evidence:
        preview = None
    elif manual_offset_seconds is None:
        actions.append({
            "action": "director_confirmed_retime", "priority": "medium",
            "reason": "Sparse visual samples do not support a reliable automatic offset estimate.",
            "recommendation": "Review the sampled frames against the dialogue and enter a director-confirmed offset (within ±1.5 seconds) to create a non-destructive retimed acting preview.",
            "automatic_edit": False,
        })
        preview = None
    else:
        offset = _finite(manual_offset_seconds, "manual_offset_seconds")
        preview = build_retimed_acting_candidate(acting_track, offset)
        actions.append({
            "action": "retimed_acting_preview", "priority": "medium",
            "reason": "A director-confirmed global timing offset was applied to a separate acting-track candidate.",
            "recommendation": "Preview the shifted facial, phoneme, word and facial-performance timing on the character before approval.",
            "offset_seconds": round(offset, 4),
            "automatic_edit": False,
        })
    if not actions:
        actions.append({
            "action": "manual_review", "priority": "low",
            "reason": "The available sparse evidence does not establish a specific correction.",
            "recommendation": "Review the original frames and dialogue before making any changes.",
            "automatic_edit": False,
        })
    return {
        "format": "hifield_lip_sync_correction_plan_v1",
        "correction_id": uuid.uuid4().hex,
        "shot_id": report.get("shot_id"),
        "dialogue_asset_id": report.get("dialogue_asset_id"),
        "source_acting_id": acting_track.get("acting_id"),
        "source_video_job_id": report.get("video_job_id"),
        "status": "preview_ready" if preview else "awaiting_director_offset",
        "actions": actions,
        "action_count": len(actions),
        "preview_acting_track": preview,
        "safety": [
            "Original footage, dialogue audio, EDL and saved acting track remain unchanged.",
            "A retiming offset must be confirmed by a human; sparse visual samples are not precise enough to infer phoneme timing.",
            "Approval saves a new acting-track version and retains the original for rollback.",
            "Run fresh visual lip-sync and film-wide synchronization reviews after applying a correction.",
        ],
        "limitations": [
            "A global offset cannot fix local phoneme errors, coarticulation or variable drift within a line.",
            "Word boundaries are audio-timed; phoneme boundaries remain estimated within each word.",
            "A new facial track only helps when the selected GLB has compatible morph targets and the acting preview is reviewed.",
        ],
    }
