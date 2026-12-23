import json
import urllib.error
import urllib.request
import uuid
from pathlib import Path

from .config import settings
from .providers import EngineConfigurationError
from .platform_services import record_usage_event


class AudioProviderError(RuntimeError):
    pass


def generate_speech(text: str, voice: str, instructions: str) -> dict:
    """Create an MP3 voice performance using the configured speech endpoint."""
    if not settings.api_key:
        raise EngineConfigurationError("Speech generation needs HIFIELD_API_KEY in engine/.env.")
    payload = {
        "model": settings.audio_model,
        "input": text,
        "voice": voice,
        "instructions": instructions,
        "response_format": "mp3",
    }
    request = urllib.request.Request(
        f"{settings.api_base}/audio/speech",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Authorization": f"Bearer {settings.api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=settings.request_timeout) as response:
            audio_bytes = response.read()
        if not audio_bytes or not (audio_bytes.startswith(b"ID3") or audio_bytes[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
            raise AudioProviderError("Speech provider returned an empty or unrecognized MP3 response.")
        root = Path(__file__).resolve().parent.parent / settings.media_dir / "audio"
        root.mkdir(parents=True, exist_ok=True)
        filename = f"{uuid.uuid4().hex}.mp3"
        (root / filename).write_bytes(audio_bytes)
        record_usage_event(None, "speech_generation", settings.provider, settings.audio_model, len(text), "characters", {"voice": voice})
        return {
            "id": filename[:-4],
            "url": f"/media/audio/{filename}",
            "voice": voice,
            "model": settings.audio_model,
            "format": "mp3",
            "characters": len(text),
            "text": text,
        }
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1200]
        raise AudioProviderError(f"Speech provider returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AudioProviderError(f"Could not reach speech provider: {exc}") from exc
