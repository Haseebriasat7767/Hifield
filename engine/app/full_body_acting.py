"""Coordinated full-body emotional acting and authored reactive performance cues.

This layer shapes existing procedural body channels using director-authored beats.
It does not infer emotion, intention, relationships or physical contact.
"""
from __future__ import annotations

import math
from typing import Any

FORMAT = "hifield_full_body_acting_v1"
EMOTION = {
    "neutral": {},
    "happy": {"spine_pitch": -0.012, "clavicle_lift.L": 0.018, "clavicle_lift.R": 0.018,
              "upper_arm_swing.L": 0.035, "upper_arm_swing.R": -0.035},
    "sad": {"spine_pitch": 0.035, "spine_sway": -0.012, "clavicle_lift.L": -0.025,
            "clavicle_lift.R": -0.025, "head_pitch": 0.025},
    "angry": {"spine_pitch": -0.028, "clavicle_lift.L": 0.035, "clavicle_lift.R": 0.035,
              "elbow_bend.L": 0.045, "elbow_bend.R": 0.045},
    "fearful": {"spine_pitch": 0.028, "clavicle_lift.L": 0.055, "clavicle_lift.R": 0.055,
                "elbow_bend.L": 0.065, "elbow_bend.R": 0.065},
    "surprised": {"spine_pitch": -0.018, "clavicle_lift.L": 0.065, "clavicle_lift.R": 0.065,
                  "head_pitch": -0.025},
    "disgusted": {"spine_pitch": 0.018, "head_pitch": 0.018},
    "contempt": {"spine_pitch": -0.008, "head_yaw": 0.018},
}
GESTURES = {
    "open": {"upper_arm_swing.L": 0.12, "upper_arm_swing.R": -0.12,
             "elbow_bend.L": -0.035, "elbow_bend.R": -0.035},
    "restrained": {"upper_arm_swing.L": -0.045, "upper_arm_swing.R": 0.045,
                   "elbow_bend.L": 0.055, "elbow_bend.R": 0.055},
    "defensive": {"elbow_bend.L": 0.12, "elbow_bend.R": 0.12,
                  "clavicle_lift.L": 0.04, "clavicle_lift.R": 0.04},
    "point": {"upper_arm_swing.R": -0.18, "elbow_bend.R": -0.08, "wrist_turn.R": 0.12},
    "reach": {"upper_arm_swing.R": -0.14, "elbow_bend.R": -0.04},
    "withdraw": {"spine_pitch": 0.035, "upper_arm_swing.L": -0.045, "upper_arm_swing.R": 0.045},
    "grounded": {"spine_sway": 0.0, "pelvis_sway": 0.0, "hip_shift": 0.0},
}
REACTIONS = {
    "partner_speaks": {"head_yaw": 0.045, "gaze_x": 0.22},
    "interruption": {"head_yaw": -0.09, "head_pitch": -0.035, "gaze_x": -0.25},
    "reveal": {"head_pitch": -0.055, "clavicle_lift.L": 0.045, "clavicle_lift.R": 0.045},
    "threat": {"spine_pitch": 0.035, "elbow_bend.L": 0.06, "elbow_bend.R": 0.06},
    "silence": {"head_pitch": 0.018, "gesture_intensity": -0.12},
    "touch": {"head_yaw": 0.025, "gaze_x": 0.12},
}
SIGNED = {"spine_pitch", "spine_sway", "pelvis_sway", "head_pitch", "head_yaw",
          "gaze_x", "gaze_y", "upper_arm_swing.L", "upper_arm_swing.R",
          "wrist_turn.L", "wrist_turn.R", "hip_shift"}


def _num(value: Any, name: str, low: float, high: float) -> float:
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must be numeric.") from exc
    if not math.isfinite(result) or not low <= result <= high:
        raise ValueError(f"{name} must be between {low} and {high}.")
    return result


def direct_full_body_acting(acting_track: dict[str, Any],
                            beats: list[dict[str, Any]] | None = None,
                            character_profile: dict[str, Any] | None = None) -> dict[str, Any]:
    frames = acting_track.get("keyframes") or []
    if not frames or len(frames) > 36001:
        raise ValueError("Acting track must contain 1–36001 keyframes.")
    beats = beats or []
    if not isinstance(beats, list) or len(beats) > 40:
        raise ValueError("At most 40 authored body acting beats are supported.")
    profile = character_profile or {}
    if not isinstance(profile, dict) or len(profile) > 80:
        raise ValueError("Character profile must be a bounded object.")
    emotion_gain = _num(profile.get("body_emotion_gain", 0.55), "body_emotion_gain", 0, 1)
    gesture_gain = _num(profile.get("body_gesture_gain", 0.65), "body_gesture_gain", 0, 1)
    duration = _num(acting_track.get("duration_seconds", 0), "duration_seconds", 0.01, 1200)
    normalized = []
    for i, beat in enumerate(beats):
        if not isinstance(beat, dict):
            raise ValueError("Each body acting beat must be an object.")
        emotion = str(beat.get("emotion", "neutral")).lower()
        if emotion not in EMOTION:
            raise ValueError(f"Unsupported body emotion in beat {i + 1}.")
        start = _num(beat.get("start_seconds"), "start_seconds", 0, duration)
        end = _num(beat.get("end_seconds"), "end_seconds", 0, duration)
        if end <= start:
            raise ValueError("Body beat end_seconds must follow start_seconds.")
        intensity = _num(beat.get("intensity", 0.7), "intensity", 0, 1)
        gesture = str(beat.get("gesture", "")).lower()
        reaction = str(beat.get("reaction", "")).lower()
        posture = str(beat.get("posture", "")).lower()
        if gesture and gesture not in GESTURES:
            raise ValueError("Unsupported authored gesture.")
        if reaction and reaction not in REACTIONS:
            raise ValueError("Unsupported authored reaction.")
        if posture and posture not in {"upright", "forward", "withdrawn", "relaxed"}:
            raise ValueError("Unsupported authored posture.")
        gaze_x = _num(beat.get("gaze_x", 0), "gaze_x", -1, 1)
        gaze_y = _num(beat.get("gaze_y", 0), "gaze_y", -1, 1)
        normalized.append({"emotion": emotion, "start_seconds": start, "end_seconds": end,
                           "intensity": intensity, "gesture": gesture, "reaction": reaction,
                           "posture": posture, "gaze_x": gaze_x, "gaze_y": gaze_y,
                           "has_gaze": "gaze_x" in beat or "gaze_y" in beat})

    output = []
    active_count = reaction_count = gesture_count = 0
    for index, source in enumerate(frames):
        second = _num(source.get("time_seconds", index / int(acting_track.get("fps", 24))),
                      "frame time", 0, duration)
        channels = dict(source.get("body_channels") or {})
        for beat in normalized:
            if not beat["start_seconds"] <= second <= beat["end_seconds"]:
                continue
            span = beat["end_seconds"] - beat["start_seconds"]
            edge = min(1.0, (second - beat["start_seconds"]) / min(0.2, span / 2),
                       (beat["end_seconds"] - second) / min(0.2, span / 2))
            gain = max(0.0, edge) * beat["intensity"]
            if gain <= 0:
                continue
            active_count += 1
            for key, value in EMOTION[beat["emotion"]].items():
                channels[key] = float(channels.get(key, 0)) + value * gain * emotion_gain
            if beat["gesture"]:
                gesture_count += 1
                for key, value in GESTURES[beat["gesture"]].items():
                    channels[key] = float(channels.get(key, 0)) + value * gain * gesture_gain
            if beat["reaction"]:
                reaction_count += 1
                for key, value in REACTIONS[beat["reaction"]].items():
                    channels[key] = float(channels.get(key, 0)) + value * gain
            if beat["posture"]:
                posture = {"upright": -0.018, "forward": -0.04,
                           "withdrawn": 0.04, "relaxed": 0.012}[beat["posture"]]
                channels["spine_pitch"] = float(channels.get("spine_pitch", 0)) + posture * gain
            if beat["has_gaze"]:
                channels["gaze_x"] = beat["gaze_x"]
                channels["gaze_y"] = beat["gaze_y"]
        bounded = {}
        for key, value in channels.items():
            if isinstance(value, (int, float)) and math.isfinite(float(value)):
                lo, hi = (-1.0, 1.0) if key in SIGNED or key.startswith("gaze_") else (0.0, 1.0)
                bounded[key] = round(max(lo, min(hi, float(value))), 4)
        output.append({**source, "body_channels": bounded})
    available = sorted({key for frame in output for key in frame["body_channels"]})
    return {
        "format": FORMAT, "duration_seconds": duration, "fps": acting_track.get("fps", 24),
        "keyframes": output, "keyframe_count": len(output),
        "channel_groups": {"body_and_gaze": available},
        "summary": {"authored_beats": len(normalized), "active_emotional_frames": active_count,
                    "gesture_frames": gesture_count, "reactive_frames": reaction_count,
                    "body_emotion_gain": emotion_gain, "body_gesture_gain": gesture_gain},
        "limitations": [
            "Body emotion and reactions are authored deterministic cues, not inferred psychological states.",
            "Gestures are additive joint-channel suggestions; IK, balance and contact constraints remain separate solvers.",
            "Reaction labels do not detect another actor's live speech or events; timing must be authored or supplied by choreography.",
            "The character rig must contain compatible body controls; review retargeted motion on the actual asset.",
        ],
    }
