import base64
import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from .config import settings
from .providers import EngineConfigurationError
from .platform_services import record_usage_event
from .provider_gateway import candidates, api_base, retryable_status

class MediaProviderError(RuntimeError):
    pass

def generate_image(prompt: str, size: str, quality: str, owner_id: str | None = None) -> dict:
    """Generate an image using the ordered image route and persist the first valid result."""
    if not settings.api_key:
        raise EngineConfigurationError("Image generation needs HIFIELD_API_KEY in engine/.env.")
    try:
        route = candidates("image", settings.provider, settings.image_model, {"openai_compatible"})
    except ValueError as exc:
        raise EngineConfigurationError(str(exc)) from exc
    last_error = None
    for candidate in route:
        model = candidate["model"]
        payload = {"model": model, "prompt": prompt, "size": size, "quality": quality, "n": 1}
        request = urllib.request.Request(
            f"{api_base(candidate, settings.api_base)}/images/generations",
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
            if owner_id:
                safe_owner = "".join(ch for ch in str(owner_id) if ch.isalnum() or ch in "-_")[:80] or "user"
                root = root / "characters" / safe_owner / "images"
                media_url_prefix = f"/media/characters/{safe_owner}/images"
            else:
                # Unowned generated images are retained only for legacy internal callers;
                # public API handlers always provide the authenticated account ID.
                media_url_prefix = "/media"
            root.mkdir(parents=True, exist_ok=True)
            filename = f"{uuid.uuid4().hex}.png"
            local_path = root / filename
            local_path.write_bytes(image_bytes)
            media_url = f"{media_url_prefix}/{filename}"
            storage_bucket = None
            storage_object_key = None
            if owner_id and settings.media_storage_backend == "supabase":
                try:
                    from .supabase_storage import upload_file, create_signed_download_url_for_key
                    stored = upload_file(owner_id, "images", f"generated/{filename}", local_path, "image/png")
                    storage_bucket = stored["bucket"]
                    storage_object_key = stored["key"]
                    media_url = "supabase-object://" + stored["key"]
                    playback_url = create_signed_download_url_for_key(stored["key"], expires_in=300)
                except Exception as exc:
                    raise MediaProviderError("Generated image could not be persisted to private shared storage.") from exc
            else:
                playback_url = media_url
            record_usage_event(owner_id, "image_generation", candidate["provider"], model, 1, "images", {"size": size, "quality": quality})
            return {"id": filename[:-4], "url": playback_url, "storage_ref": media_url if media_url.startswith("supabase-object://") else None,
                    "storage_bucket": storage_bucket, "storage_object_key": storage_object_key,
                    "prompt": prompt, "provider": candidate["provider"], "model": model, "size": size,
                    "quality": quality, "route_attempts": route.index(candidate) + 1}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            last_error = MediaProviderError(f"Image provider {candidate['provider']}/{model} returned HTTP {exc.code}: {detail}")
            if not retryable_status(exc.code):
                raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = MediaProviderError(f"Could not reach image provider {candidate['provider']}/{model}: {exc}")
        except (KeyError, IndexError, TypeError, ValueError, json.JSONDecodeError) as exc:
            raise MediaProviderError(f"Image provider {candidate['provider']}/{model} returned an invalid image response: {exc}") from exc
    raise last_error or MediaProviderError("No image provider route could complete the request.")
