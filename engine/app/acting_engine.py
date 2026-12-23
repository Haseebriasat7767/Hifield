"""Unified audio-driven facial, gaze and full-body acting performance."""
from __future__ import annotations

from typing import Any
from .audio_alignment import transcribe_word_timestamps, build_audio_aligned_animation
from .performance_director import build_character_performance_director

DELIVERY_PROFILE = {
    "whisper": ("restrained", 0.5),
    "natural": ("conversational", 0.7),
    "restrained": ("restrained", 0.55),
    "projected": ("confident", 0.85),
    "shout": ("emphatic", 1.1),
    "singing": ("storytelling", 0.8),
    "urgent": ("emphatic", 0.95),
}


def build_audio_driven_acting(project_id: str, character_name: str, audio_url: str,
                              emotion: str = "neutral", delivery: str = "natural",
                              fps: int = 24, performance_style: str | None = None,
                              acting_intensity: float | None = None) -> dict[str, Any]:
    """Create one synchronized performance track from a single transcription."""
    if delivery not in DELIVERY_PROFILE:
        raise ValueError("Unsupported dialogue delivery preset.")
    if fps not in (12, 24, 30):
        raise ValueError("FPS must be 12, 24 or 30.")
    default_style, default_intensity = DELIVERY_PROFILE[delivery]
    style = performance_style or default_style
    intensity = default_intensity if acting_intensity is None else float(acting_intensity)
    if not 0.25 <= intensity <= 1.5:
        raise ValueError("Acting intensity must be between 0.25 and 1.5.")

    # Share one word-timestamp transcription between face and body engines.
    aligned = transcribe_word_timestamps(audio_url)
    face = build_audio_aligned_animation(
        project_id, character_name, audio_url, fps=fps,
        emotion=emotion, delivery=delivery, aligned_data=aligned,
    )
    body = build_character_performance_director(
        project_id, character_name, audio_url, fps=fps,
        acting_intensity=intensity, performance_style=style, aligned_data=aligned,
    )
    count = min(len(face["keyframes"]), len(body["keyframes"]))
    frames = []
    for index in range(count):
        facial = face["keyframes"][index]
        physical = body["keyframes"][index]
        frames.append({
            "frame": index,
            "time_seconds": round(index / fps, 4),
            "word": facial.get("word") or physical.get("word"),
            "viseme": facial.get("viseme", "neutral"),
            "vocal_energy": physical.get("vocal_energy", 0.0),
            "pitch_hz": physical.get("pitch_hz", 0.0),
            "delivery_level": physical.get("delivery_level", "quiet"),
            "facial_channels": facial["channels"],
            "body_channels": physical["channels"],
        })

    duration = min(float(face["duration_seconds"]), float(body["duration_seconds"]))
    return {
        "format": "hifield_audio_driven_acting_v1",
        "acting_id": body["performance_id"],
        "project_id": project_id,
        "character_name": character_name,
        "audio_url": audio_url,
        "dialogue": aligned["text"],
        "language": aligned.get("language"),
        "duration_seconds": round(duration, 3),
        "fps": fps,
        "emotion": emotion,
        "delivery": delivery,
        "performance_style": style,
        "acting_intensity": intensity,
        "timing_method": "shared_audio_word_timestamps_plus_pcm_energy_and_pitch",
        "aligned_words": aligned["words"],
        "vocal_features": body["vocal_features"],
        "director_beats": body["director_beats"],
        "keyframes": frames,
        "keyframe_count": len(frames),
        "channel_groups": {
            "facial": sorted({key for frame in frames for key in frame["facial_channels"]}),
            "body_and_gaze": sorted({key for frame in frames for key in frame["body_channels"]}),
        },
        "limitations": [
            "Word boundaries are audio-timed; visemes inside each word are estimated from spelling, not phoneme-level forced alignment.",
            "Body gestures, head motion and gaze are procedural performance suggestions, not captured biomechanics or inferred intention.",
            "Vocal energy and pitch are acoustic measurements and do not identify emotion.",
            "Eye gaze channels require compatible eye bones; facial channels require matching shape keys.",
            "A human animator should review the acting before final rendering.",
        ],
    }
