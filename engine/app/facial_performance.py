"""Authored, time-varying facial emotion and gaze performance tracks.

Emotion labels and beat timing are director-authored controls. This module does not
infer psychological state from voice, text, face or other biometric signals.
"""
from __future__ import annotations

import math
import uuid
from typing import Any

EMOTIONS = {"neutral", "happy", "sad", "angry", "fearful", "surprised", "disgusted", "contempt"}
_PROFILES = {
    "neutral": {},
    "happy": {"smile": 0.72, "cheek_raise": 0.55, "eye_squint": 0.18, "brow_raise": 0.12},
    "sad": {"frown": 0.62, "brow_raise": 0.28, "eye_squint": 0.12},
    "angry": {"brow_furrow": 0.78, "eye_squint": 0.48, "jaw_tension": 0.62, "frown": 0.28},
    "fearful": {"eye_wide": 0.78, "brow_raise": 0.72, "jaw_tension": 0.22},
    "surprised": {"eye_wide": 0.9, "brow_raise": 0.88, "jaw_tension": 0.12},
    "disgusted": {"nose_wrinkle": 0.72, "upper_lip_raise": 0.58, "eye_squint": 0.32},
    "contempt": {"smirk": 0.62, "eye_squint": 0.24},
}


class FacialPerformanceError(ValueError):
    pass


def _number(value: Any, label: str, low: float, high: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise FacialPerformanceError(f"{label} must be numeric.") from exc
    if not math.isfinite(result) or not low <= result <= high:
        raise FacialPerformanceError(f"{label} must be between {low} and {high}.")
    return result


def build_facial_performance_track(
    duration_seconds: float,
    fps: int = 24,
    emotion_beats: list[dict[str, Any]] | None = None,
    default_emotion: str = "neutral",
) -> dict[str, Any]:
    duration = _number(duration_seconds, "duration_seconds", 0.1, 1200)
    if fps not in (12, 24, 30):
        raise FacialPerformanceError("FPS must be 12, 24 or 30.")
    if default_emotion not in EMOTIONS:
        raise FacialPerformanceError("Unsupported default emotion.")
    if emotion_beats is None:
        emotion_beats = []
    if not isinstance(emotion_beats, list) or len(emotion_beats) > 40:
        raise FacialPerformanceError("Provide no more than 40 authored emotion beats.")

    normalized = []
    for index, beat in enumerate(emotion_beats):
        if not isinstance(beat, dict):
            raise FacialPerformanceError("Each emotion beat must be an object.")
        emotion = str(beat.get("emotion", default_emotion)).lower()
        if emotion not in EMOTIONS:
            raise FacialPerformanceError(f"Unsupported emotion in beat {index + 1}.")
        start = _number(beat.get("start_seconds"), "start_seconds", 0, duration)
        end = _number(beat.get("end_seconds"), "end_seconds", 0, duration)
        if end <= start:
            raise FacialPerformanceError("Emotion beat end_seconds must be after start_seconds.")
        intensity = _number(beat.get("intensity", 0.7), "intensity", 0, 1)
        gaze_x = _number(beat.get("gaze_x", 0), "gaze_x", -1, 1)
        gaze_y = _number(beat.get("gaze_y", 0), "gaze_y", -1, 1)
        normalized.append({
            "start_seconds": start, "end_seconds": end, "emotion": emotion,
            "intensity": intensity, "gaze_x": gaze_x, "gaze_y": gaze_y,
            "direction": str(beat.get("direction", ""))[:240],
        })

    frame_count = min(int(math.ceil(duration * fps)) + 1, 36001)
    frames = []
    fade = 0.14
    for frame in range(frame_count):
        seconds = min(duration, frame / fps)
        channels: dict[str, float] = {}
        active = []
        for beat in normalized:
            if not beat["start_seconds"] <= seconds <= beat["end_seconds"]:
                continue
            edge_in = min(1.0, (seconds - beat["start_seconds"]) / fade) if fade else 1.0
            edge_out = min(1.0, (beat["end_seconds"] - seconds) / fade) if fade else 1.0
            envelope = max(0.0, min(1.0, edge_in, edge_out))
            gain = envelope * beat["intensity"]
            active.append((beat, gain))
            for name, value in _PROFILES[beat["emotion"]].items():
                channels[name] = min(1.0, channels.get(name, 0.0) + value * gain)
        if active:
            total = sum(gain for _, gain in active)
            gaze_x = sum(beat["gaze_x"] * gain for beat, gain in active) / max(total, 1e-6)
            gaze_y = sum(beat["gaze_y"] * gain for beat, gain in active) / max(total, 1e-6)
            emotion = active[-1][0]["emotion"]
        else:
            emotion = default_emotion
            channels.update({name: value * 0.35 for name, value in _PROFILES[default_emotion].items()})
            gaze_x = gaze_y = 0.0
        # A restrained, deterministic blink cycle; rigs may override it in animation.
        blink_period = max(12, fps * 3)
        phase = frame % blink_period
        blink = 0.9 if frame > 0 and phase in (blink_period - 2, blink_period - 1) else (0.35 if frame > 0 and phase == blink_period - 3 else 0.0)
        channels["blink.L"] = blink
        channels["blink.R"] = blink
        channels["gaze_x"] = round(max(-1.0, min(1.0, gaze_x)), 4)
        channels["gaze_y"] = round(max(-1.0, min(1.0, gaze_y)), 4)
        frames.append({
            "frame": frame, "time_seconds": round(seconds, 4),
            "emotion": emotion, "channels": {key: round(value, 4) for key, value in channels.items()},
        })

    return {
        "format": "hifield_facial_performance_v1",
        "performance_id": uuid.uuid4().hex,
        "fps": fps, "duration_seconds": duration,
        "source": "director_authored_emotion_beats",
        "beats": normalized, "keyframes": frames, "keyframe_count": len(frames),
        "available_emotions": sorted(EMOTIONS),
        "limitations": [
            "Emotion beats are authored performance direction, not emotion recognition or psychological assessment.",
            "Facial controls are generic blendshape suggestions; visible results require matching rig morph targets or shape keys.",
            "Gaze is a normalized direction cue and requires compatible eye controls; head/eye IK is not solved here.",
            "Blink timing is procedural and should be reviewed against the character's performance.",
        ],
    }
