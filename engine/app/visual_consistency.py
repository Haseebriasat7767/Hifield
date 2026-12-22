"""Local visual-reference comparison for character and production asset continuity.

Uses perceptual hashing and coarse colour histograms as deterministic screening signals.
It is not semantic recognition and must not be treated as proof of identity.
"""
import re
from pathlib import Path
from PIL import Image, ImageOps
from .config import settings

class VisualComparisonError(ValueError):
    pass

MEDIA_ROOT = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
MAX_IMAGE_BYTES = 20 * 1024 * 1024

def _resolve_media(url: str) -> Path:
    value = url.strip()
    if not value.startswith("/media/") or "?" in value or "#" in value:
        raise VisualComparisonError("Only local /media/ image URLs are accepted.")
    relative = value[len("/media/"):]
    if not relative or "\\" in relative or any(part in ("", ".", "..") for part in relative.split("/")):
        raise VisualComparisonError("Invalid media path.")
    path = (MEDIA_ROOT / relative).resolve()
    if MEDIA_ROOT not in path.parents or not path.is_file():
        raise VisualComparisonError("Image was not found in the local media library.")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise VisualComparisonError("Image exceeds the 20 MB comparison limit.")
    return path

def _load(path: Path):
    try:
        with Image.open(path) as source:
            if source.format not in ("PNG", "JPEG", "WEBP"):
                raise VisualComparisonError("Comparison supports PNG, JPEG and WebP images.")
            source.verify()
        with Image.open(path) as source:
            return ImageOps.exif_transpose(source).convert("RGB")
    except VisualComparisonError:
        raise
    except Exception as exc:
        raise VisualComparisonError("The selected file is not a readable image.") from exc

def _dhash(image):
    sample = ImageOps.grayscale(image).resize((9, 8), Image.Resampling.LANCZOS)
    pixels = list(sample.getdata())
    bits = 0
    for y in range(8):
        for x in range(8):
            bits = (bits << 1) | int(pixels[y * 9 + x] > pixels[y * 9 + x + 1])
    return bits

def _histogram(image):
    thumb = ImageOps.fit(image, (64, 64)).convert("RGB")
    bins = [0] * 12
    for r, g, b in thumb.getdata():
        bins[(r // 64)] += 1
        bins[4 + (g // 64)] += 1
        bins[8 + (b // 64)] += 1
    total = sum(bins) or 1
    return [v / total for v in bins]

def compare_visuals(reference_url: str, candidate_url: str, entity_name: str):
    reference = _load(_resolve_media(reference_url))
    candidate = _load(_resolve_media(candidate_url))
    distance = (_dhash(reference) ^ _dhash(candidate)).bit_count()
    hash_similarity = max(0.0, 1.0 - distance / 64.0)
    left, right = _histogram(reference), _histogram(candidate)
    histogram_similarity = max(0.0, 1.0 - sum(abs(a-b) for a,b in zip(left,right)) / 2.0)
    score = round((hash_similarity * 0.65 + histogram_similarity * 0.35) * 100, 1)
    if score >= 85:
        verdict = "strong_visual_match"
        guidance = "Strong low-level visual similarity. Still review identity, costume and scene context manually."
    elif score >= 65:
        verdict = "review_recommended"
        guidance = "Some visual traits differ. Inspect framing, lighting, costume and appearance before approval."
    else:
        verdict = "possible_visual_drift"
        guidance = "Large low-level visual difference. Do not treat this candidate as a continuity match without human review."
    return {
        "entity_name": entity_name,
        "reference_url": reference_url,
        "candidate_url": candidate_url,
        "similarity_score": score,
        "perceptual_hash_similarity": round(hash_similarity * 100, 1),
        "colour_distribution_similarity": round(histogram_similarity * 100, 1),
        "verdict": verdict,
        "guidance": guidance,
        "method": "64-bit difference hash + 12-bin RGB histogram",
        "limitations": [
            "This is an image-similarity screening signal, not face recognition or semantic identity verification.",
            "Different camera angles, crops, lighting and poses can lower the score even when the subject is the same.",
            "Similar-looking images can score highly even when they depict different subjects.",
            "Human approval remains required before changing project canon."
        ]
    }
