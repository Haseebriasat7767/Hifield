import json
import shutil
import subprocess
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .config import settings
from .providers import EngineConfigurationError
from .platform_services import record_usage_event
from .provider_gateway import candidates, api_base, retryable_status


class AudioProviderError(RuntimeError):
    pass


def generate_speech(text: str, voice: str, instructions: str, user_id: str | None = None) -> dict:
    """Create an MP3 voice performance using the ordered speech route."""
    if not user_id:
        raise AudioProviderError("Authenticated account ownership is required for speech output.")
    if not settings.api_key:
        raise EngineConfigurationError("Speech generation needs HIFIELD_API_KEY in engine/.env.")
    try:
        route = candidates("speech", settings.provider, settings.audio_model, {"openai_compatible"})
    except ValueError as exc:
        raise EngineConfigurationError(str(exc)) from exc
    last_error = None
    for index, candidate in enumerate(route):
        model = candidate["model"]
        payload = {"model": model, "input": text, "voice": voice, "instructions": instructions, "response_format": "mp3"}
        request = urllib.request.Request(
            f"{api_base(candidate, settings.api_base)}/audio/speech",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
                audio_bytes = response.read()
            if not audio_bytes or not (audio_bytes.startswith(b"ID3") or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
                raise AudioProviderError("Speech provider returned an empty or unrecognized MP3 response.")
            safe_user = "".join(ch for ch in str(user_id) if ch.isalnum() or ch in "-_")[:80] or "user"
            root = Path(__file__).resolve().parent.parent / settings.media_dir / "characters" / safe_user / "audio"
            root.mkdir(parents=True, exist_ok=True)
            filename = f"{uuid.uuid4().hex}.mp3"
            audio_path = root / filename
            audio_path.write_bytes(audio_bytes)
            media_url = f"/media/characters/{safe_user}/audio/{filename}"
            storage_bucket = None
            storage_object_key = None
            if settings.media_storage_backend == "supabase":
                try:
                    from .supabase_storage import upload_file
                    stored = upload_file(user_id, "audio", f"speech/{filename}", audio_path, "audio/mpeg")
                    storage_bucket = stored["bucket"]
                    storage_object_key = stored["key"]
                    media_url = "supabase-object://" + stored["key"]
                except Exception as exc:
                    raise AudioProviderError("Generated speech could not be persisted to private shared storage.") from exc
            duration_seconds = None
            ffprobe = shutil.which("ffprobe")
            if ffprobe:
                try:
                    probe = subprocess.run(
                        [ffprobe, "-v", "error", "-show_entries", "format=duration",
                         "-of", "default=noprint_wrappers=1:nokey=1", str(audio_path)],
                        capture_output=True, text=True, timeout=15, check=True,
                    )
                    duration_seconds = float(probe.stdout.strip())
                except (OSError, ValueError, subprocess.SubprocessError):
                    duration_seconds = None
            record_usage_event(user_id, "speech_generation", candidate["provider"], model, len(text), "characters", {"voice": voice})
            return {"id": filename[:-4], "url": media_url, "storage_bucket": storage_bucket,
                    "storage_object_key": storage_object_key, "voice": voice, "provider": candidate["provider"], "model": model, "format": "mp3", "characters": len(text), "text": text, "duration_seconds": duration_seconds, "route_attempts": index + 1}
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")[:1200]
            last_error = AudioProviderError(f"Speech provider {candidate['provider']}/{model} returned HTTP {exc.code}: {detail}")
            if not retryable_status(exc.code):
                raise last_error from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            last_error = AudioProviderError(f"Could not reach speech provider {candidate['provider']}/{model}: {exc}")
    raise last_error or AudioProviderError("No speech provider route could complete the request.")
