"""Create conservative, reviewable correction actions from an audio/visual sync report.

This module proposes timeline edits only. It never mutates source media, audio assets,
acting tracks, or the edit decision list.
"""
from __future__ import annotations

import math
import uuid
from typing import Any


def _finite(value: Any, fallback: float = 0.0) -> float:
    try:
        result = float(value if value is not None else fallback)
    except (TypeError, ValueError):
        return fallback
    return result if math.isfinite(result) else fallback


def build_sync_correction_plan(report: dict[str, Any]) -> dict[str, Any]:
    if report.get("format") != "hifield_audio_visual_sync_v1":
        raise ValueError("A valid Hifield audio-visual synchronization report is required.")
    film_duration = max(0.0, _finite(report.get("duration_seconds")))
    if film_duration <= 0:
        raise ValueError("The synchronization report has no usable picture duration.")

    actions: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()

    def add(code: str, asset_id: str | None, action: str, priority: str,
            reason: str, recommendation: str, **details: Any) -> None:
        key = (code, asset_id or "")
        if key in seen:
            return
        seen.add(key)
        actions.append({
            "action_id": uuid.uuid4().hex,
            "code": code,
            "asset_id": asset_id,
            "action": action,
            "priority": priority,
            "reason": reason[:500],
            "recommendation": recommendation[:500],
            "details": details,
            "requires_human_approval": True,
            "automatically_applied": False,
        })

    for issue in report.get("issues", [])[:500]:
        code = str(issue.get("code") or "")
        asset_id = str(issue.get("asset_id") or "") or None
        if code == "dialogue_outside_picture" or code == "sound_asset_outside_picture":
            item = next((x for x in report.get("audio_timeline", []) if str(x.get("asset_id")) == asset_id), {})
            start = max(0.0, _finite(item.get("start_seconds")))
            end = max(start, _finite(item.get("end_seconds")))
            overrun = max(0.0, end - film_duration)
            if overrun > 0.02:
                add(code, asset_id, "trim_audio_tail", "high" if code.startswith("dialogue") else "medium",
                    issue.get("detail", "Audio extends beyond picture."),
                    "Trim only the out-of-picture tail, unless the off-screen continuation is intentional.",
                    suggested_start_seconds=round(start, 3),
                    suggested_duration_seconds=round(max(0.05, film_duration - start), 3),
                    estimated_trim_seconds=round(overrun, 3))
            else:
                add(code, asset_id, "review_picture_coverage", "medium",
                    issue.get("detail", "Audio is not fully covered by picture."),
                    "Inspect the audio and shot timeline; the uncovered interval may be intentional off-screen dialogue or an edit gap.",
                    picture_coverage=item.get("picture_coverage"))
        elif code == "same_character_dialogue_overlap":
            add(code, asset_id, "resolve_dialogue_overlap", "high",
                issue.get("detail", "Dialogue takes overlap for the same character."),
                "Choose the intended take or retime one line after checking the performance and edit. Do not auto-shift dialogue.",
                related_asset_id=issue.get("related_asset_id"))
        elif code == "missing_acting_track":
            add(code, asset_id, "generate_acting_track", "high",
                issue.get("detail", "Dialogue has no linked acting track."),
                "Generate a unified audio-driven acting track from this exact active dialogue asset, then review face and body timing.")
        elif code == "acting_duration_drift":
            entry = next((x for x in report.get("audio_timeline", []) if str(x.get("asset_id")) == asset_id), {})
            acting = entry.get("acting_track") or {}
            audio_duration = _finite(entry.get("duration_seconds"))
            acting_duration = _finite(acting.get("duration_seconds"))
            rate = audio_duration / acting_duration if acting_duration > 0 else 1.0
            add(code, asset_id, "retime_acting_track", "medium",
                issue.get("detail", "Acting duration differs from dialogue."),
                "Rebuild the acting track against the active audio take; use this rate only as a preview retime, not as a substitute for re-alignment.",
                audio_duration_seconds=round(audio_duration, 3),
                acting_duration_seconds=round(acting_duration, 3),
                suggested_preview_rate=round(max(0.8, min(1.25, rate)), 4))
        elif code == "speech_timing_exceeds_audio":
            add(code, asset_id, "realign_speech_timing", "high",
                issue.get("detail", "Speech timing exceeds the audio take."),
                "Re-run word timestamp transcription and phoneme estimation from the active dialogue audio; inspect names, pauses and final consonants.")
        elif code == "incomplete_picture":
            add(code, None, "complete_shot_generation", "high",
                issue.get("detail", "A planned shot is incomplete."),
                "Finish or explicitly remove this planned shot before approving final synchronization.",
                shot_id=issue.get("shot_id"))

    priority_order = {"high": 0, "medium": 1, "low": 2}
    actions.sort(key=lambda x: (priority_order.get(x["priority"], 3), x["code"], x.get("asset_id") or ""))
    return {
        "format": "hifield_audio_visual_correction_plan_v1",
        "plan_id": report.get("plan_id"),
        "correction_plan_id": uuid.uuid4().hex,
        "film_duration_seconds": round(film_duration, 3),
        "source_review_id": report.get("review_id"),
        "action_count": len(actions),
        "actions": actions,
        "status": "needs_human_review" if actions else "no_corrections_suggested",
        "safety": [
            "No audio, picture, acting track or EDL is changed by this plan.",
            "Every proposed action requires human review and explicit editing.",
            "Off-screen dialogue and intentional overlaps may be valid creative choices.",
            "Suggested timing and preview rates are advisory, not waveform-verified corrections."
        ],
    }
