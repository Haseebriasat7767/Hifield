"""Unified audio-driven facial, gaze and full-body acting performance."""
from __future__ import annotations

from typing import Any
from .audio_alignment import transcribe_word_timestamps, build_audio_aligned_animation
from .performance_director import build_character_performance_director
from .phoneme_alignment import build_phoneme_timeline
from .facial_performance import build_facial_performance_track
from .facial_reconstruction import reconstruct_facial_performance
from .facial_acting_intelligence import direct_facial_acting
from .full_body_acting import direct_full_body_acting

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
                              acting_intensity: float | None = None,
                              emotion_beats: list[dict[str, Any]] | None = None,
                              character_profile: dict[str, Any] | None = None) -> dict[str, Any]:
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
    phoneme_track = build_phoneme_timeline(aligned["words"], fps=fps)
    facial_track = build_facial_performance_track(
        min(float(face["duration_seconds"]), float(body["duration_seconds"])),
        fps=fps, emotion_beats=emotion_beats, default_emotion=emotion,
    )
    phonemes = phoneme_track["phonemes"]
    viseme_channels = {
        "closed": {"jaw_open": 0.02, "mouth_wide": 0.0, "mouth_round": 0.0, "mouth_closed": 0.92, "teeth_show": 0.0},
        "teeth": {"jaw_open": 0.16, "mouth_wide": 0.28, "mouth_round": 0.0, "mouth_closed": 0.0, "teeth_show": 0.72},
        "round": {"jaw_open": 0.42, "mouth_wide": 0.0, "mouth_round": 0.88, "mouth_closed": 0.0, "teeth_show": 0.0},
        "wide": {"jaw_open": 0.34, "mouth_wide": 0.88, "mouth_round": 0.0, "mouth_closed": 0.0, "teeth_show": 0.0},
        "tongue": {"jaw_open": 0.24, "mouth_wide": 0.12, "mouth_round": 0.0, "mouth_closed": 0.0, "teeth_show": 0.12},
        "open": {"jaw_open": 0.60, "mouth_wide": 0.10, "mouth_round": 0.0, "mouth_closed": 0.0, "teeth_show": 0.0},
        "neutral": {"jaw_open": 0.0, "mouth_wide": 0.0, "mouth_round": 0.0, "mouth_closed": 0.0, "teeth_show": 0.0},
    }
    count = min(len(face["keyframes"]), len(body["keyframes"]))
    frames = []
    for index in range(count):
        facial = face["keyframes"][index]
        physical = body["keyframes"][index]
        second = index / fps
        active_phone = next((item for item in phonemes if item["start"] <= second < item["end"]), None)
        phoneme = active_phone["phone"] if active_phone else None
        viseme = active_phone["viseme"] if active_phone else "neutral"
        face_channels = dict(facial["channels"])
        authored_face = facial_track["keyframes"][index]["channels"]
        for channel, value in authored_face.items():
            if channel not in {"gaze_x", "gaze_y"}:
                face_channels[channel] = value
        physical_channels = dict(physical["channels"])
        if emotion_beats:
            physical_channels["gaze_x"] = authored_face.get("gaze_x", physical_channels.get("gaze_x", 0.0))
            physical_channels["gaze_y"] = authored_face.get("gaze_y", physical_channels.get("gaze_y", 0.0))
        mouth = viseme_channels[viseme]
        for channel, value in mouth.items():
            face_channels[channel] = round(value * (1.0 if viseme == "neutral" else (0.85 + 0.15 * intensity)), 3)
        frames.append({
            "frame": index,
            "time_seconds": round(second, 4),
            "word": (active_phone or {}).get("word") or facial.get("word") or physical.get("word"),
            "phoneme": phoneme,
            "viseme": viseme,
            "vocal_energy": physical.get("vocal_energy", 0.0),
            "pitch_hz": physical.get("pitch_hz", 0.0),
            "delivery_level": physical.get("delivery_level", "quiet"),
            "facial_channels": face_channels,
            "body_channels": physical_channels,
        })

    duration = min(float(face["duration_seconds"]), float(body["duration_seconds"]))
    result = {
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
        "timing_method": "shared_audio_word_timestamps_plus_estimated_ipa_or_grapheme_phone_sequence_plus_pcm_energy_and_pitch",
        "phoneme_timeline": phoneme_track,
        "facial_performance": facial_track,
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
            "Phone sequence uses eSpeak IPA when installed or a grapheme fallback; phone times are estimated within ASR word spans, not acoustic forced alignment.",
            "Body gestures, head motion and gaze are procedural performance suggestions, not captured biomechanics or inferred intention.",
            "Vocal energy and pitch are acoustic measurements and do not identify emotion.",
            "Eye gaze channels require compatible eye bones; facial channels require matching shape keys or blendshapes.",
            "Emotion beats are authored direction and are not inferred psychological states; missing blendshapes will not visibly deform the face.",
            "A human animator should review the acting before final rendering.",
        ],
    }
    facial_reconstruction = reconstruct_facial_performance(result, character_profile=character_profile)
    result["facial_reconstruction"] = facial_reconstruction
    advanced_facial = direct_facial_acting(facial_reconstruction, emotion_beats, character_profile)
    advanced_body = direct_full_body_acting(advanced_facial, emotion_beats, character_profile)
    result["facial_acting_intelligence"] = advanced_facial
    result["full_body_acting_intelligence"] = advanced_body
    result["keyframes"] = advanced_body["keyframes"]
    result["keyframe_count"] = advanced_body["keyframe_count"]
    result["channel_groups"]["facial"] = advanced_facial["channel_groups"]["facial"]
    result["channel_groups"]["body_and_gaze"] = advanced_body["channel_groups"]["body_and_gaze"]
    result["facial_reconstruction_summary"] = {
        "format": facial_reconstruction["format"],
        "channels_generated": facial_reconstruction["quality"]["channels_generated"],
        "phonemes_used": facial_reconstruction["phonemes_used"],
        "emotion_beats_used": facial_reconstruction["emotion_beats_used"],
        "coarticulation_transition_seconds": facial_reconstruction["quality"]["coarticulation_transition_seconds"],
        "advanced_facial_acting": advanced_facial["summary"],
        "full_body_acting": advanced_body["summary"],
    }
    return result
