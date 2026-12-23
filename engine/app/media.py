import base64
import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from .config import settings
from .providers import EngineConfigurationError
from .platform_services import record_usage_event

class MediaProviderError(RuntimeError):
    pass

def generate_image(prompt: str, size: str, quality: str) -> dict:
    """Generate one image through the configured Images API and persist it locally."""
    if not settings.api_key:
        raise EngineConfigurationError("Image generation needs HIFIELD_API_KEY in engine/.env.")
    payload = {"model": settings.image_model, "prompt": prompt, "size": size, "quality": quality, "n": 1}
    request = urllib.request.Request(
        f"{settings.api_base}/images/generations",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
            result = json.loads(response.read().decode("utf-8"))
        encoded = result["data"][0]["b64_json"]
        image_bytes = base64.b64decode(encoded, validate=True)
        root = Path(__file__).resolve().parent.parent / settings.media_dir
        root.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.png"
        (root / filename).write_bytes(image_bytes)
        record_usage_event(None, "image_generation", settings.provider, settings.image_model, 1, "images", {"size": size, "quality": quality})
        return {"id": filename[:-4], "url": f"/media/{filename}", "prompt": prompt, "model": settings.image_model, "size": size, "quality": quality}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise MediaProviderError(f"Image provider returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise MediaProviderError(f"Could not reach image provider: {exc}") from exc
    except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
        raise MediaProviderError(f"Image provider returned an invalid image response: {exc}") from exc
