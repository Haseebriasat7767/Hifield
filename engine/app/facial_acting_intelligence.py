"""Advanced authored facial acting: asymmetry, gaze intent and micro-expression accents.

This deterministic director layer enriches existing timed facial tracks. It never
infers psychological states; all emotional direction is explicitly authored.
"""
from __future__ import annotations

import math
from typing import Any

FORMAT = "hifield_facial_acting_intelligence_v1"
PROFILES = {
    "happy": {"smile": 0.32, "cheek_raise": 0.22, "eye_squint": 0.08},
    "sad": {"frown": 0.28, "brow_raise": 0.16},
    "angry": {"brow_furrow": 0.3, "jaw_tension": 0.24, "eye_squint": 0.18},
    "fearful": {"eye_wide": 0.3, "brow_raise": 0.26},
    "surprised": {"eye_wide": 0.36, "brow_raise": 0.32},
    "disgusted": {"nose_wrinkle": 0.28, "upper_lip_raise": 0.24},
    "contempt": {"smirk": 0.3, "eye_squint": 0.1},
    "neutral": {},
}
ALLOWED = set(PROFILES)


def _finite(value: Any, name: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if not math.isfinite(number) or not low <= number <= high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return number


def direct_facial_acting(facial_track: dict[str, Any],
                         beats: list[dict[str, Any]] | None = None,
                         character_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Return a new track with subtle asymmetric accents and authored micro-expressions."""
    frames = facial_track.get("keyframes") or []
    if not frames or len(frames) > 36001:
        raise ValueError("Facial acting track must contain 1–36001 keyframes.")
    if not isinstance(beats or [], list) or len(beats or []) > 40:
        raise ValueError("At most 40 authored facial acting beats are supported.")
    duration = _finite(facial_track.get("duration_seconds", 0), "duration_seconds", 0.01, 1200)
    profile = character_profile or {}
    if not isinstance(profile, dict) or len(profile) > 80:
        raise ValueError("Character profile must be a bounded object.")
    asymmetry_gain = _finite(profile.get("asymmetry_gain", 0.35), "asymmetry_gain", 0, 1)
    micro_gain = _finite(profile.get("micro_expression_gain", 0.45), "micro_expression_gain", 0, 1)
    normalized = []
    for index, beat in enumerate(beats or []):
        if not isinstance(beat, dict):
            raise ValueError("Each acting beat must be an object.")
        emotion = str(beat.get("emotion", "neutral")).lower()
        if emotion not in ALLOWED:
            raise ValueError(f"Unsupported emotion in acting beat {index + 1}.")
        start = _finite(beat.get("start_seconds"), "start_seconds", 0, duration)
        end = _finite(beat.get("end_seconds"), "end_seconds", 0, duration)
        if end <= start:
            raise ValueError("Acting beat end_seconds must follow start_seconds.")
        intensity = _finite(beat.get("intensity", 0.7), "intensity", 0, 1)
        asymmetry = _finite(beat.get("asymmetry", 0), "asymmetry", -1, 1)
        gaze_x = _finite(beat.get("gaze_x", 0), "gaze_x", -1, 1)
        gaze_y = _finite(beat.get("gaze_y", 0), "gaze_y", -1, 1)
        micro = str(beat.get("micro_expression", "")).lower()
        if micro and micro not in ALLOWED:
            raise ValueError("micro_expression must be a supported authored emotion.")
        micro_at = _finite(beat.get("micro_expression_seconds", (start + end) / 2),
                           "micro_expression_seconds", start, end)
        normalized.append({
            "emotion": emotion, "start_seconds": start, "end_seconds": end,
            "intensity": intensity, "asymmetry": asymmetry, "gaze_x": gaze_x,
            "gaze_y": gaze_y, "eye_contact": bool(beat.get("eye_contact", False)),
            "micro_expression": micro, "micro_expression_seconds": micro_at,
        })

    output, active_micro = [], 0
    for index, source in enumerate(frames):
        second = _finite(source.get("time_seconds", index / int(facial_track.get("fps", 24))),
                         "frame time", 0, duration)
        channels = dict(source.get("facial_channels") or {})
        active = [b for b in normalized if b["start_seconds"] <= second <= b["end_seconds"]]
        for beat in active:
            span = beat["end_seconds"] - beat["start_seconds"]
            edge = min(1.0, (second - beat["start_seconds"]) / min(0.16, span / 2),
                       (beat["end_seconds"] - second) / min(0.16, span / 2))
            gain = max(0.0, edge) * beat["intensity"]
            for name, value in PROFILES[beat["emotion"]].items():
                channels[name] = max(float(channels.get(name, 0)), value * gain)
            if beat["eye_contact"]:
                # Center gaze toward the scene partner/camera during authored contact beats.
                channels["gaze_x"] = float(channels.get("gaze_x", beat["gaze_x"])) * (1 - gain)
                channels["gaze_y"] = float(channels.get("gaze_y", beat["gaze_y"])) * (1 - gain)
            else:
                channels["gaze_x"] = beat["gaze_x"]
                channels["gaze_y"] = beat["gaze_y"]
            # Signed asymmetry biases left/right controls without changing speech visemes.
            bias = beat["asymmetry"] * asymmetry_gain * gain
            for base in ("smile", "frown", "brow_raise", "brow_furrow", "eye_squint"):
                value = float(channels.get(base, 0))
                if value > 0:
                    channels[base + ".L"] = max(0.0, min(1.0, value * (1 + bias)))
                    channels[base + ".R"] = max(0.0, min(1.0, value * (1 - bias)))
            micro = beat["micro_expression"]
            if micro:
                distance = abs(second - beat["micro_expression_seconds"])
                pulse = max(0.0, 1.0 - distance / 0.12) * micro_gain * beat["intensity"]
                if pulse > 0:
                    active_micro += 1
                    for name, value in PROFILES[micro].items():
                        channels[name] = max(float(channels.get(name, 0)), value * pulse)
        for key, value in list(channels.items()):
            if isinstance(value, (int, float)) and math.isfinite(float(value)):
                channels[key] = round(max(-1.0 if key in {"gaze_x", "gaze_y"} else 0.0, min(1.0, float(value))), 4)
        output.append({**source, "facial_channels": channels})
    available = sorted({key for frame in output for key in frame.get("facial_channels", {})})
    return {
        "format": FORMAT, "duration_seconds": duration, "fps": facial_track.get("fps", 24),
        "keyframes": output, "keyframe_count": len(output),
        "channel_groups": {"facial": available},
        "summary": {"authored_beats": len(normalized), "micro_expression_frames": active_micro,
                    "asymmetry_gain": asymmetry_gain, "micro_expression_gain": micro_gain,
                    "gaze_directed_beats": sum(1 for b in normalized if b["eye_contact"] or b["gaze_x"] or b["gaze_y"])},
        "limitations": [
            "Emotion labels and gaze targets are authored creative direction, not inferred mental states.",
            "Micro-expressions are deterministic short pulses, not learned performance capture.",
            "Left/right channels require compatible asymmetric rig targets; generic rigs may ignore them.",
            "Eye contact is a normalized gaze cue; eye-bone IK and target tracking are not solved here.",
        ],
    }
