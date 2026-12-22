"""Vision-model semantic continuity checks for Hifield media.

The evaluator compares identity-defining traits while explicitly discounting
camera angle, crop, pose and lighting changes. Scores are probabilistic signals.
"""
import base64
import io
import json
import urllib.error
import urllib.request
from PIL import Image, ImageOps
from .config import settings
from .visual_consistency import _resolve_media, _load

class SemanticEvaluationError(RuntimeError):
    pass

def _image_data_url(url: str) -> str:
    image = _load(_resolve_media(url))
    image.thumbnail((1280, 1280), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii")

def compare_semantic_identity(reference_url: str, candidate_url: str, entity_name: str, description: str = "", visual_attributes: dict | None = None) -> dict:
    if not settings.api_key:
        raise SemanticEvaluationError("Set HIFIELD_API_KEY to enable semantic visual evaluation.")
    model = settings.vision_model
    if not model:
        raise SemanticEvaluationError("Set HIFIELD_VISION_MODEL to a vision-capable model.")
    prompt = (
        "Compare IMAGE 1 (approved canonical reference) with IMAGE 2 (candidate video frame). "
        f"The entity is {entity_name}. Canonical description: {description}. "
        f"Known attributes: {json.dumps(visual_attributes or {}, ensure_ascii=False)}. "
        "Determine whether the same specific character/object is depicted. Prioritize stable identity "
        "evidence: facial structure and distinctive features when visible, hair, age presentation, "
        "unique markings, silhouette, signature accessories, costume details and object geometry. "
        "Do NOT treat camera angle, shot size, crop, pose, expression, perspective, exposure, white "
        "balance, shadows or lighting direction alone as identity drift. If a feature is occluded or "
        "not visible, mark it unknown rather than mismatched. Do not infer a face match when the face "
        "is too small, turned away or obscured. Return only JSON with keys: identity_match (true/false/null), "
        "confidence (0-100), face_visible (true/false), face_match (true/false/null), "
        "stable_traits_match (array of strings), differences (array of strings), "
        "camera_or_lighting_change (array of strings), rationale (short string). "
        "Use null identity_match when evidence is insufficient. Be conservative; never claim certainty."
    )
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": "You are a careful visual continuity evaluator. Return valid JSON only."},
            {"role": "user", "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": _image_data_url(reference_url), "detail": "high"}},
                {"type": "image_url", "image_url": {"url": _image_data_url(candidate_url), "detail": "high"}}
            ]}
        ],
        "temperature": 0.1,
        "max_tokens": 700,
        "response_format": {"type": "json_object"}
    }
    request = urllib.request.Request(
        f"{settings.api_base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"},
        method="POST"
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        content = result["choices"][0]["message"]["content"]
        parsed = json.loads(content)
        confidence = max(0, min(100, float(parsed.get("confidence", 0))))
        match = parsed.get("identity_match")
        if match not in (True, False, None):
            match = None
        return {
            "method": "vision_model_semantic_identity",
            "model": model,
            "identity_match": match,
            "confidence": round(confidence, 1),
            "face_visible": bool(parsed.get("face_visible", False)),
            "face_match": parsed.get("face_match") if parsed.get("face_match") in (True, False, None) else None,
            "stable_traits_match": parsed.get("stable_traits_match", [])[:12],
            "differences": parsed.get("differences", [])[:12],
            "camera_or_lighting_change": parsed.get("camera_or_lighting_change", [])[:8],
            "rationale": str(parsed.get("rationale", ""))[:1000],
            "verdict": "match" if match is True and confidence >= 70 else ("mismatch" if match is False and confidence >= 70 else "uncertain")
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:800]
        raise SemanticEvaluationError(f"Vision provider returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise SemanticEvaluationError(f"Could not reach the vision provider: {exc}") from exc
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise SemanticEvaluationError(f"Vision model returned an invalid response: {exc}") from exc
