"""Helpers for review-gated dialogue replacement and performance direction."""
from __future__ import annotations

EMOTIONS = {"neutral", "happy", "sad", "angry", "fearful", "surprised"}
DELIVERIES = {"whisper", "natural", "restrained", "projected", "shout", "singing", "urgent"}


def build_delivery_instructions(instructions: str, emotion: str, delivery: str) -> str:
    emotion = str(emotion or "neutral").lower()
    delivery = str(delivery or "natural").lower()
    if emotion not in EMOTIONS:
        raise ValueError("Unsupported dialogue emotion preset.")
    if delivery not in DELIVERIES:
        raise ValueError("Unsupported dialogue delivery style.")
    base = str(instructions or "Natural cinematic dialogue delivery.").strip()
    return (
        f"Emotional intention: {emotion}. Vocal delivery: {delivery}. "
        "Preserve the exact supplied words; do not add, omit, or paraphrase dialogue. "
        + base[:1000]
    )


def build_candidate_asset(generated: dict, *, character: str, text: str, voice: str,
                          start: float, duration: float, replaces_asset_id: str | None,
                          emotion: str, delivery: str, lip_sync: dict) -> dict:
    return {
        "id": generated["id"],
        "url": generated["url"],
        "label": f"{character} — corrected dialogue",
        "character": character,
        "text": text,
        "voice": voice,
        "start": float(start),
        "duration": float(duration),
        "volume": 100,
        "fade_in": 0,
        "fade_out": 0,
        "provider": generated.get("provider"),
        "model": generated.get("model"),
        "status": "pending_approval",
        "replaces_asset_id": replaces_asset_id,
        "emotion": emotion,
        "delivery": delivery,
        "lip_sync": lip_sync,
        "approval_note": None,
    }
