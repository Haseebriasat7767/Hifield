"""Dialogue-aware editorial decision support for Hifield's final cut.

This module proposes edit decisions; it never changes source footage or an EDL.
"""
from __future__ import annotations

from typing import Any


def _beat(shot: dict[str, Any]) -> str:
    text = " ".join(str(shot.get(key) or "") for key in ("action", "shot_size", "camera_movement")).lower()
    rules = (
        ("reaction", ("react", "reaction", "listens", "hears", "realizes", "looks")),
        ("impact", ("impact", "hits", "explodes", "crashes", "falls", "strikes")),
        ("reveal", ("reveal", "discovers", "opens", "appears", "uncover")),
        ("movement", ("enters", "exits", "walk", "runs", "crosses", "turns")),
        ("establishing", ("establishing", "wide", "landscape", "location")),
        ("dialogue", ("dialogue", "speaks", "talks", "conversation")),
    )
    for label, words in rules:
        if any(word in text for word in words):
            return label
    return "general"


def build_final_cut_report(director_report: dict, dialogue_assets: list[dict] | None = None) -> dict:
    shots = director_report.get("shot_sequence") or []
    if not shots:
        raise ValueError("A completed director shot sequence is required.")
    dialogue = [asset for asset in (dialogue_assets or [])
                if asset.get("kind") in (None, "dialogue") or asset.get("role") == "dialogue"]
    cursor = 0.0
    scene_map: dict[str, list[dict]] = {}
    recommendations = []
    for index, shot in enumerate(shots):
        duration = max(0.1, float(shot.get("duration_seconds") or 5))
        start = float(shot.get("timeline_start_seconds", cursor))
        end = start + duration
        scene_id = str(shot.get("scene_id") or "unassigned")
        scene_map.setdefault(scene_id, []).append(shot)
        overlaps = []
        for asset in dialogue:
            a_start = max(0.0, float(asset.get("start", 0) or 0))
            a_duration = max(0.0, float(asset.get("duration", asset.get("duration_seconds", 0)) or 0))
            a_end = a_start + a_duration
            if a_duration and a_start < end and a_end > start:
                overlaps.append({"asset_id": asset.get("id"), "start": round(a_start, 3),
                                 "end": round(a_end, 3), "overlap_seconds": round(max(0, min(end, a_end)-max(start, a_start)), 3)})
        beat = _beat(shot)
        action = str(shot.get("action") or "Review the visual action.")
        decision = "hold"
        suggested_trim = {"in_seconds": 0.0, "out_seconds": 0.0}
        reason = "Preserve the planned shot duration pending human picture review."
        if duration > 12:
            decision = "review_trim"
            suggested_trim["out_seconds"] = round(min(duration - 1.5, max(0.5, duration * 0.15)), 3)
            reason = "Long shot: check for a completed action beat or dead time before trimming."
        elif duration < 1.0:
            decision = "review_extend"
            reason = "Very short shot: verify that the visual information is readable at playback speed."
        if beat == "reaction" and duration < 1.5:
            decision = "review_extend"
            reason = "Reaction beats often need readable screen time; check the performance before shortening."
        if overlaps:
            reason += " Dialogue overlaps this shot; preserve the spoken phrase and lip-sync before applying any trim."
        recommendations.append({
            "shot_id": shot.get("shot_id"), "scene_id": scene_id, "timeline_start_seconds": round(start, 3),
            "timeline_end_seconds": round(end, 3), "beat": beat, "editorial_decision": decision,
            "suggested_trim": suggested_trim, "dialogue_overlaps": overlaps, "reason": reason,
            "action_summary": action,
        })
        cursor = max(cursor, end)
    scenes = []
    for scene_id, scene_shots in scene_map.items():
        ids = [item.get("shot_id") for item in scene_shots]
        scenes.append({
            "scene_id": scene_id, "shot_ids": ids,
            "duration_seconds": round(sum(float(item.get("duration_seconds") or 0) for item in scene_shots), 3),
            "beat_sequence": [_beat(item) for item in scene_shots],
            "editorial_note": "Check that the scene progresses from setup to action/reaction and has a deliberate exit.",
        })
    return {
        "status": "recommendations_ready_for_human_review",
        "review_type": "dialogue_aware_editorial_decision_support",
        "shots_reviewed": len(recommendations), "scenes_reviewed": len(scenes),
        "dialogue_assets_checked": len(dialogue), "scene_map": scenes,
        "shot_decisions": recommendations,
        "release_note": "Recommendations only. No footage, timeline, dialogue, or original cut was modified.",
        "limitations": [
            "Beat labels are keyword-based from shot-plan metadata, not semantic video understanding.",
            "Dialogue alignment uses supplied asset start/duration metadata, not word-level or phoneme-level synchronization.",
            "Suggested trims are advisory and must be checked against the actual video and spoken performance.",
        ],
    }
