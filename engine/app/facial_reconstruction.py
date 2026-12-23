"""Dialogue-led facial performance reconstruction from timed phones and authored emotion.

This is a deterministic animator-assist layer: word timing is audio-derived,
phone timing is estimated within words, and emotional direction is authored.
It does not infer a person's real emotional state.
"""
from __future__ import annotations

import math
from typing import Any
from .phoneme_alignment import build_phoneme_timeline

FORMAT = "hifield_facial_reconstruction_v1"

# Canonical Hifield controls. Values are normalized blendshape weights.
VISEMES = {
    "closed": {"jaw_open": 0.015, "mouth_closed": 0.92, "lip_press": 0.18},
    "teeth": {"jaw_open": 0.16, "teeth_show": 0.72, "mouth_wide": 0.22, "lower_lip_down": 0.18},
    "round": {"jaw_open": 0.36, "mouth_round": 0.82, "mouth_pucker": 0.48, "mouth_funnel": 0.36},
    "wide": {"jaw_open": 0.30, "mouth_wide": 0.82, "smile": 0.08},
    "tongue": {"jaw_open": 0.22, "mouth_wide": 0.10, "tongue_out": 0.18},
    "open": {"jaw_open": 0.58, "mouth_wide": 0.12},
    "neutral": {},
}

# Optional target names let Stage/Blender map the same semantic channel to rigs.
RIG_TARGETS = {
    "jaw_open": ["Jaw_Open", "jawOpen", "jaw_open", "viseme_aa"],
    "mouth_wide": ["Mouth_Wide", "mouthWide", "mouth_wide", "viseme_ih"],
    "mouth_round": ["Mouth_Round", "mouthRound", "mouth_round", "viseme_ou"],
    "mouth_closed": ["Mouth_Closed", "mouthClosed", "mouth_closed", "viseme_mbp"],
    "mouth_pucker": ["Mouth_Pucker", "mouthPucker", "mouth_pucker"],
    "mouth_funnel": ["Mouth_Funnel", "mouthFunnel", "mouth_funnel"],
    "lip_press": ["Mouth_Press", "mouthPress", "lip_press"],
    "teeth_show": ["Teeth_Show", "teeth_show"],
    "tongue_out": ["Tongue_Out", "tongueOut", "tongue_out"],
    "lower_lip_down": ["Lower_Lip_Down", "mouthLowerDownLeft", "mouthLowerDownRight"],
    "smile": ["Smile", "smile", "mouthSmileLeft", "mouthSmileRight"],
    "frown": ["Frown", "frown", "mouthFrownLeft", "mouthFrownRight"],
    "smirk": ["Smirk", "smirk", "mouthSmileLeft"],
    "brow_raise": ["Brow_Raise", "brow_raise", "browInnerUp"],
    "brow_furrow": ["Brow_Furrow", "brow_furrow", "browDownLeft", "browDownRight"],
    "cheek_raise": ["Cheek_Raise", "cheek_raise", "cheekSquintLeft", "cheekSquintRight"],
    "eye_squint": ["Eye_Squint", "eye_squint", "eyeSquintLeft", "eyeSquintRight"],
    "eye_wide": ["Eye_Wide", "eye_wide", "eyeWideLeft", "eyeWideRight"],
    "nose_wrinkle": ["Nose_Wrinkle", "nose_wrinkle", "noseSneerLeft", "noseSneerRight"],
    "upper_lip_raise": ["Upper_Lip_Raise", "upper_lip_raise", "mouthUpperUpLeft", "mouthUpperUpRight"],
    "jaw_tension": ["Jaw_Tension", "jaw_tension"],
    "blink.L": ["Blink_L", "blink.L", "eyeBlinkLeft"],
    "blink.R": ["Blink_R", "blink.R", "eyeBlinkRight"],
}

def _clamp(value: Any) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(number):
        return 0.0
    return max(0.0, min(1.0, number))

def _mix(a: dict[str, float], b: dict[str, float], amount: float) -> dict[str, float]:
    amount = max(0.0, min(1.0, amount))
    keys = set(a) | set(b)
    return {key: a.get(key, 0.0) * (1.0 - amount) + b.get(key, 0.0) * amount for key in keys}

def _phone_at(phones: list[dict[str, Any]], seconds: float) -> tuple[dict[str, Any] | None, int]:
    for index, phone in enumerate(phones):
        if float(phone["start"]) <= seconds < float(phone["end"]):
            return phone, index
    return None, -1

def _speech_channels(phones: list[dict[str, Any]], seconds: float, transition: float) -> tuple[dict[str, float], str, str | None]:
    phone, index = _phone_at(phones, seconds)
    if phone is None:
        return {}, "neutral", None
    viseme = str(phone.get("viseme", "neutral"))
    current = VISEMES.get(viseme, VISEMES["neutral"])
    # Cross-fade neighboring visemes around phoneme boundaries to reduce popping.
    if index > 0:
        boundary = float(phone["start"])
        if boundary - transition <= seconds < boundary + transition:
            previous = VISEMES.get(str(phones[index - 1].get("viseme", "neutral")), VISEMES["neutral"])
            current = _mix(previous, current, (seconds - (boundary - transition)) / (2.0 * transition))
    if index + 1 < len(phones):
        boundary = float(phone["end"])
        if boundary - transition <= seconds < boundary + transition:
            following = VISEMES.get(str(phones[index + 1].get("viseme", "neutral")), VISEMES["neutral"])
            current = _mix(current, following, (seconds - (boundary - transition)) / (2.0 * transition))
    return current, viseme, str(phone.get("phone") or "") or None

def _expression_at(track: dict[str, Any], index: int, seconds: float) -> tuple[dict[str, float], str]:
    frames = track.get("keyframes") or []
    if not frames:
        return {}, "neutral"
    if index < len(frames):
        frame = frames[index]
        return {k: _clamp(v) for k, v in (frame.get("channels") or {}).items()}, str(frame.get("emotion", "neutral"))
    frame = frames[-1]
    return {k: _clamp(v) for k, v in (frame.get("channels") or {}).items()}, str(frame.get("emotion", "neutral"))

def reconstruct_facial_performance(acting_track: dict[str, Any], transition_seconds: float = 0.045,
                                   smoothing: float = 0.28, character_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    """Build a non-destructive facial track using estimated phones + authored expressions."""
    if acting_track.get("format") != "hifield_audio_driven_acting_v1":
        raise ValueError("Unsupported source acting-track format.")
    try:
        transition = float(transition_seconds); smoothing = float(smoothing)
    except (TypeError, ValueError) as exc:
        raise ValueError("Transition and smoothing controls must be numeric.") from exc
    if not math.isfinite(transition) or not 0.01 <= transition <= 0.12:
        raise ValueError("transition_seconds must be between 0.01 and 0.12.")
    if not math.isfinite(smoothing) or not 0.0 <= smoothing <= 0.8:
        raise ValueError("smoothing must be between 0 and 0.8.")
    source_frames = acting_track.get("keyframes") or []
    if not source_frames or len(source_frames) > 36001:
        raise ValueError("Acting track must contain 1–36001 facial/body keyframes.")
    phoneme_track = acting_track.get("phoneme_timeline") or {}
    phones = phoneme_track.get("phonemes") or []
    if not phones and acting_track.get("aligned_words"):
        phoneme_track = build_phoneme_timeline(acting_track["aligned_words"], fps=int(acting_track.get("fps", 24)))
        phones = phoneme_track.get("phonemes") or []
    if not phones:
        raise ValueError("Audio-aligned words or a valid phoneme timeline are required to reconstruct speech articulation.")
    if len(phones) > 20000:
        raise ValueError("Phoneme timeline exceeds the supported limit.")
    for phone in phones:
        start, end = float(phone.get("start", -1)), float(phone.get("end", -1))
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError("Phoneme timeline contains invalid timing.")
    expression_track = acting_track.get("facial_performance") or {}
    duration = float(acting_track.get("duration_seconds", 0))
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Acting duration must be positive.")
    profile = character_profile or {}
    if not isinstance(profile, dict) or len(profile) > 80:
        raise ValueError("Character facial profile must be a bounded object.")
    gain = _clamp(profile.get("expression_gain", 1.0))
    if "expression_gain" not in profile:
        gain = 1.0
    # Profile can suppress channels the target rig does not support, but does not
    # fabricate rig compatibility. Actual morph discovery happens in Stage/Blender.
    disabled_values = profile.get("disabled_channels", [])
    if not isinstance(disabled_values, list) or any(not isinstance(item, str) for item in disabled_values):
        raise ValueError("disabled_channels must be a list of channel names.")
    disabled = set(disabled_values)
    if len(disabled) > 40:
        raise ValueError("Too many disabled facial channels.")
    fps = int(acting_track.get("fps", 24))
    frames, previous = [], {}
    transition_count = 0
    for index, source in enumerate(source_frames):
        seconds = min(duration, float(source.get("time_seconds", index / fps)))
        speech, viseme, phone = _speech_channels(phones, seconds, transition)
        base = {k: _clamp(v) for k, v in (source.get("facial_channels") or {}).items()}
        authored, emotion = _expression_at(expression_track, index, seconds)
        # Speech owns articulation controls; authored emotion adds brows, cheeks,
        # eye and affect controls. Mouth expression blends are kept subordinate.
        merged = dict(base)
        for key, value in authored.items():
            if key not in {"gaze_x", "gaze_y"}:
                merged[key] = max(merged.get(key, 0.0), value)
        for key, value in speech.items():
            if key in {"smile", "frown"}:
                merged[key] = max(merged.get(key, 0.0), value * 0.25)
            else:
                merged[key] = value
        # Small character-profile gains are bounded and applied to expression only.
        expression_keys = {"smile","frown","smirk","brow_raise","brow_furrow","cheek_raise",
                           "eye_squint","eye_wide","nose_wrinkle","upper_lip_raise","jaw_tension"}
        for key in expression_keys:
            if key in merged:
                merged[key] = _clamp(merged[key] * gain)
        # Prevent contradictory controls and invalid combinations.
        if merged.get("mouth_closed", 0) > 0.5:
            for key in ("mouth_wide", "mouth_round", "mouth_pucker", "mouth_funnel"):
                merged[key] = min(merged.get(key, 0), 0.18)
        if merged.get("eye_wide", 0) > 0.55:
            merged["eye_squint"] = min(merged.get("eye_squint", 0), 0.25)
        if merged.get("brow_furrow", 0) > 0.6:
            merged["brow_raise"] = min(merged.get("brow_raise", 0), 0.35)
        # One-pole temporal smoothing for non-articulation channels only.
        for key, value in list(merged.items()):
            if key not in {"jaw_open","mouth_wide","mouth_round","mouth_closed","mouth_pucker","mouth_funnel","teeth_show","tongue_out","lip_press","lower_lip_down"} and key in previous:
                merged[key] = previous[key] * smoothing + value * (1.0 - smoothing)
        for key in disabled:
            merged.pop(key, None)
        for key in list(merged):
            merged[key] = round(_clamp(merged[key]), 4)
        previous = dict(merged)
        frame = {
            "frame": int(source.get("frame", index)), "time_seconds": round(seconds, 4),
            "facial_channels": merged,
            "body_channels": dict(source.get("body_channels") or {}),
            "word": source.get("word"), "phoneme": phone, "viseme": viseme,
            "emotion": emotion,
        }
        frames.append(frame)
        if speech:
            transition_count += 1
    available = sorted({key for frame in frames for key in frame["facial_channels"]})
    return {
        "format": FORMAT, "character_name": acting_track.get("character_name"),
        "source_acting_id": acting_track.get("acting_id"), "duration_seconds": duration,
        "fps": fps, "keyframes": frames, "keyframe_count": len(frames),
        "channel_groups": {"facial": available},
        "rig_target_aliases": {key: RIG_TARGETS[key] for key in available if key in RIG_TARGETS},
        "phonemes_used": len(phones), "phoneme_method": phoneme_track.get("method", "provided"), "speech_articulation_frames": transition_count,
        "emotion_beats_used": len(expression_track.get("beats") or []),
        "character_profile": {"profile_id": profile.get("profile_id"), "expression_gain": gain,
                              "disabled_channels": sorted(disabled)},
        "quality": {"coarticulation_transition_seconds": transition, "expression_smoothing": smoothing,
                    "channels_generated": len(available), "source_frames": len(source_frames)},
        "limitations": [
            "Phone boundaries are estimated within audio-aligned words, not acoustically forced phoneme alignment.",
            "Emotion and gaze come from authored direction; no psychological state is inferred.",
            "Rig target aliases are suggestions; actual morph targets must be inspected on the loaded character.",
            "Smoothing is a deterministic filter, not learned facial motion or muscle simulation.",
        ],
    }
