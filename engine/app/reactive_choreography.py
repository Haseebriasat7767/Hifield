"""Deterministic multi-character reactive acting director.

Builds additive, reviewable attention/reaction cues over an existing choreography.
It does not infer emotion from dialogue or alter source animation keyframes.
"""
from __future__ import annotations

import math
import uuid
from typing import Any

REACTION_TYPES = {"partner_speaks", "interruption", "reveal", "threat", "silence", "touch"}
EMOTIONS = {"neutral", "happy", "sad", "angry", "fearful", "surprised", "disgusted", "contempt"}
GESTURES = {"none", "open", "restrained", "defensive", "point", "reach", "withdraw", "grounded"}
POSTURES = {"upright", "forward", "withdrawn", "relaxed"}


class ReactiveChoreographyError(ValueError):
    pass


def _bounded(value: Any, low: float, high: float, label: str) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError):
        raise ReactiveChoreographyError(f"{label} must be numeric.") from None
    if not math.isfinite(result) or result < low or result > high:
        raise ReactiveChoreographyError(f"{label} must be between {low} and {high}.")
    return result


def build_reactive_choreography(
    choreography: dict[str, Any],
    reaction_events: list[dict[str, Any]] | None = None,
    actor_profiles: dict[str, dict[str, Any]] | None = None,
    camera_shots: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Create synchronized speaker/listener attention and authored reaction cues."""
    if not isinstance(choreography, dict) or choreography.get("format") != "hifield_multi_character_choreography_v1":
        raise ReactiveChoreographyError("A valid Hifield multi-character choreography is required.")
    source_actors = choreography.get("actors") or []
    if not 2 <= len(source_actors) <= 4:
        raise ReactiveChoreographyError("Reactive choreography requires 2–4 actors.")
    names = [str(item.get("character_name", "")).strip() for item in source_actors]
    if any(not name for name in names) or len({name.casefold() for name in names}) != len(names):
        raise ReactiveChoreographyError("Choreography actor names must be unique and non-empty.")
    by_name = {name.casefold(): name for name in names}
    cues = choreography.get("dialogue_cues") or []
    if len(cues) > 80:
        raise ReactiveChoreographyError("Maximum 80 dialogue cues.")
    profiles = actor_profiles or {}
    events = reaction_events or []
    shots = camera_shots or []
    if len(events) > 100 or len(shots) > 100:
        raise ReactiveChoreographyError("Maximum 100 authored reaction events and camera shots.")

    directives: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    def add(actor: str, at: float, duration: float, kind: str, target: str | None,
            source: str, intensity: float = 0.65, emotion: str = "neutral",
            gesture: str = "none", posture: str = "upright") -> None:
        profile = profiles.get(actor, {})
        gain = _bounded(profile.get("reaction_gain", 1.0), 0.0, 1.5, "reaction_gain")
        directives.append({
            "directive_id": uuid.uuid4().hex,
            "actor": actor, "time_seconds": round(at, 3),
            "duration_seconds": round(duration, 3), "type": kind,
            "attention_target": target, "source": source,
            "intensity": round(min(1.0, max(0.0, intensity * gain)), 3),
            "emotion": emotion, "gesture": gesture, "posture": posture,
            "requires_human_review": True,
        })

    normalized_cues = []
    for cue in cues:
        speaker_key = str(cue.get("speaker", "")).casefold()
        if speaker_key not in by_name:
            raise ReactiveChoreographyError("Every dialogue speaker must exist in the choreography.")
        speaker = by_name[speaker_key]
        listener_raw = cue.get("listener")
        listener = by_name.get(str(listener_raw).casefold()) if listener_raw else next((n for n in names if n != speaker), None)
        start = _bounded(cue.get("start_seconds", 0), 0, 86400, "dialogue start")
        end = _bounded(cue.get("end_seconds", start + 2), start + 0.1, 86400, "dialogue end")
        normalized_cues.append({"speaker": speaker, "listener": listener, "start": start, "end": end})
        add(speaker, start, end-start, "speaking_attention", listener, "dialogue", 0.8)
        if listener:
            add(listener, min(end, start + 0.12), min(1.2, end-start), "active_listening",
                speaker, "partner_speaks", 0.72, gesture="restrained", posture="upright")
            add(listener, max(start, end - 0.22), min(0.45, end-start), "turn_preparation",
                speaker, "dialogue_turn", 0.45, gesture="open", posture="forward")

    normalized_cues.sort(key=lambda cue: (cue["start"], cue["end"], cue["speaker"]))

    # Overlapping turns become explicit interruption and recovery cues.
    for i, first in enumerate(normalized_cues):
        for second in normalized_cues[i+1:]:
            if second["start"] >= first["end"]:
                break
            if second["speaker"] != first["speaker"] and second["start"] > first["start"]:
                add(second["speaker"], second["start"], min(0.8, second["end"]-second["start"]),
                    "interruption", first["speaker"], "overlapping_dialogue", 0.85,
                    gesture="point", posture="forward")
                add(first["speaker"], second["start"], 0.65, "interrupted_reaction",
                    second["speaker"], "overlapping_dialogue", 0.75,
                    gesture="withdraw", posture="withdrawn")

    for event in events:
        kind = str(event.get("type", ""))
        if kind not in REACTION_TYPES:
            raise ReactiveChoreographyError(f"Unsupported reaction event type: {kind}.")
        actor_key = str(event.get("actor", "")).casefold()
        target_key = str(event.get("target", "")).casefold() if event.get("target") else ""
        if actor_key not in by_name or (target_key and target_key not in by_name):
            raise ReactiveChoreographyError("Reaction event actor and target must match choreography actors.")
        actor = by_name[actor_key]
        target = by_name.get(target_key) if target_key else None
        at = _bounded(event.get("time_seconds", 0), 0, 86400, "reaction time")
        duration = _bounded(event.get("duration_seconds", 1), 0.1, 30, "reaction duration")
        intensity = _bounded(event.get("intensity", 0.65), 0, 1, "reaction intensity")
        emotion = str(event.get("emotion", "neutral"))
        gesture = str(event.get("gesture", "none"))
        posture = str(event.get("posture", "upright"))
        if emotion not in EMOTIONS or gesture not in GESTURES or posture not in POSTURES:
            raise ReactiveChoreographyError("Unsupported authored emotion, gesture or posture.")
        add(actor, at, duration, kind, target, "authored_event", intensity, emotion, gesture, posture)
        if target and kind in {"reveal", "threat", "touch", "silence"}:
            add(target, at, min(duration, 1.5), "partner_reaction", actor,
                kind, min(1.0, intensity * 0.85), emotion, "restrained", "upright")

    # Camera coverage is advisory; never force an actor into a shot.
    for shot in shots:
        start = _bounded(shot.get("start_seconds", 0), 0, 86400, "camera shot start")
        end = _bounded(shot.get("end_seconds", start + 1), start + 0.1, 86400, "camera shot end")
        visible = {str(n).casefold() for n in shot.get("visible_characters", [])}
        active = {c["speaker"] for c in normalized_cues if c["start"] < end and c["end"] > start}
        active |= {c["listener"] for c in normalized_cues if c["listener"] and c["start"] < end and c["end"] > start}
        for actor in sorted(active):
            if visible and actor.casefold() not in visible:
                warnings.append({"code": "active_actor_off_camera", "actor": actor,
                                 "start_seconds": start, "end_seconds": end,
                                 "detail": "An active speaker or listener is not listed in this camera shot's visible cast."})

    directives.sort(key=lambda item: (item["time_seconds"], item["actor"], item["type"]))
    by_actor = {name: [item for item in directives if item["actor"] == name] for name in names}
    return {
        "format": "hifield_reactive_choreography_v1",
        "reactive_id": uuid.uuid4().hex,
        "project_id": choreography.get("project_id"),
        "source_choreography_id": choreography.get("choreography_id"),
        "fps": choreography.get("fps", 24),
        "duration_seconds": choreography.get("duration_seconds", 0),
        "actor_directives": by_actor,
        "directives": directives,
        "camera_coverage_warnings": warnings,
        "summary": {
            "actor_count": len(names), "dialogue_cues": len(cues),
            "directive_count": len(directives),
            "interruption_count": sum(d["type"] == "interruption" for d in directives),
            "reaction_event_count": len(events), "camera_coverage_warnings": len(warnings),
        },
        "source_choreography_unchanged": True,
        "approval_status": "awaiting_human_review",
        "limitations": [
            "Reactions are generated from authored dialogue timing and event cues; dialogue meaning and emotion are not inferred.",
            "Attention targets are semantic actor names; converting them to eye/head rotations requires compatible rig controls and stage coordinates.",
            "Camera coverage checks depend on supplied visible-character metadata and do not inspect rendered frames.",
            "No shared IK, physical contact, collision avoidance, balance solver or automatic animation/EDL mutation is performed.",
        ],
    }
