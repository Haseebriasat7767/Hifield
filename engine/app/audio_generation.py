"""Provider-backed generation of original music beds and sound effects."""
from __future__ import annotations
import json, os, shutil, subprocess, time, urllib.error, urllib.request, uuid
from pathlib import Path

class AudioGenerationError(RuntimeError):
    pass

def _media_root(user_id: str) -> Path:
    safe_user = "".join(ch for ch in str(user_id) if ch.isalnum() or ch in "-_")[:80] or "user"
    root = Path(__file__).resolve().parent.parent / os.getenv("HIFIELD_MEDIA_DIR", "generated") / "characters" / safe_user / "audio"
    root.mkdir(parents=True, exist_ok=True)
    return root

def _save_audio(data: bytes, suffix: str, provider: str, model: str, prompt: str, user_id: str, task: str) -> dict:
    if not user_id:
        raise AudioGenerationError("Authenticated account ownership is required for audio output.")
    if not data or len(data) < 128:
        raise AudioGenerationError("Audio provider returned an empty or invalid response.")
    if suffix == ".mp3" and not (data.startswith(b"ID3") or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")):
        raise AudioGenerationError("Provider response was not a recognized MP3 file.")
    if suffix == ".wav" and not data.startswith(b"RIFF"):
        raise AudioGenerationError("Provider response was not a recognized WAV file.")
    name = uuid.uuid4().hex + suffix
    safe_user = "".join(ch for ch in str(user_id) if ch.isalnum() or ch in "-_")[:80] or "user"
    path = _media_root(user_id) / name
    path.write_bytes(data)
    media_url = f"/media/characters/{safe_user}/audio/{name}"
    storage_bucket = None
    storage_object_key = None
    from .config import settings
    if settings.media_storage_backend == "supabase":
        try:
            from .supabase_storage import upload_file
            stored = upload_file(user_id, "audio", f"generated/{name}", path,
                                 "audio/mpeg" if suffix == ".mp3" else "audio/wav")
            storage_bucket = stored["bucket"]
            storage_object_key = stored["key"]
            media_url = "supabase-object://" + stored["key"]
        except Exception as exc:
            raise AudioGenerationError("Generated audio could not be persisted to private shared storage.") from exc
    duration = None
    ffprobe = shutil.which("ffprobe")
    if ffprobe:
        try:
            result = subprocess.run([ffprobe, "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(path)], capture_output=True, text=True, timeout=20, check=True)
            duration = float(result.stdout.strip())
        except (OSError, ValueError, subprocess.SubprocessError):
            duration = None
    from .platform_services import record_usage_event
    record_usage_event(user_id, task, provider, model, len(prompt), "characters", {"asset_id": name[:-len(suffix)], "duration_seconds": duration})
    return {"id": name.rsplit(".", 1)[0], "url": media_url, "storage_bucket": storage_bucket,
            "storage_object_key": storage_object_key, "provider": provider, "model": model,
            "format": suffix[1:], "duration_seconds": duration, "prompt": prompt}

def generate_music(prompt: str, duration_seconds: int, user_id: str) -> dict:
    """Generate an instrumental music cue with Stability Stable Audio 3.0."""
    if not user_id:
        raise AudioGenerationError("Authenticated account ownership is required for audio output.")
    key = os.getenv("HIFIELD_STABILITY_API_KEY", "")
    if not key:
        raise AudioGenerationError("Set HIFIELD_STABILITY_API_KEY to enable original music generation.")
    if not 1 <= duration_seconds <= 180:
        raise AudioGenerationError("Music duration must be between 1 and 180 seconds.")
    prompt_text = "TrackType: Music, VocalType: Instrumental. " + prompt.strip()
    boundary = "----Hifield" + uuid.uuid4().hex
    fields = {"prompt": prompt_text, "model": "stable-audio-3", "duration": str(duration_seconds), "steps": "8", "cfg_scale": "4"}
    body = b"".join((f"--{boundary}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n").encode() for k,v in fields.items()) + f"--{boundary}--\r\n".encode()
    request = urllib.request.Request("https://api.stability.ai/v2beta/audio/stable-audio/text-to-audio", data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "multipart/form-data; boundary=" + boundary, "Accept": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=90) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise AudioGenerationError(f"Stable Audio returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise AudioGenerationError(f"Could not start Stable Audio generation: {exc}") from exc
    generation_id = payload.get("id") or payload.get("generation_id")
    if not isinstance(generation_id, str) or len(generation_id) < 20:
        raise AudioGenerationError("Stable Audio did not return a valid generation ID.")
    deadline = time.monotonic() + int(os.getenv("HIFIELD_AUDIO_GENERATION_TIMEOUT", "600"))
    while time.monotonic() < deadline:
        time.sleep(max(2, int(os.getenv("HIFIELD_AUDIO_POLL_SECONDS", "10"))))
        poll = urllib.request.Request("https://api.stability.ai/v2beta/audio/results/" + generation_id, headers={"Authorization": "Bearer " + key, "Accept": "audio/*"}, method="GET")
        try:
            with urllib.request.urlopen(poll, timeout=90) as response:
                if response.status == 202:
                    continue
                audio = response.read()
                content_type = response.headers.get("Content-Type", "")
                if "audio/" not in content_type:
                    raise AudioGenerationError("Stable Audio returned a non-audio result payload.")
                suffix = ".wav" if "wav" in content_type else ".mp3"
                return _save_audio(audio, suffix, "stability", "stable-audio-3", prompt_text, user_id, "music_generation")
        except urllib.error.HTTPError as exc:
            if exc.code == 202:
                continue
            detail = exc.read().decode("utf-8", errors="replace")[:1000]
            raise AudioGenerationError(f"Stable Audio result failed with HTTP {exc.code}: {detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AudioGenerationError(f"Could not retrieve Stable Audio result: {exc}") from exc
    raise AudioGenerationError("Stable Audio generation timed out; retry after checking provider status.")

def generate_sound_effect(prompt: str, duration_seconds: float, loop: bool, user_id: str) -> dict:
    """Generate a sound effect with ElevenLabs Sound Effects v3."""
    if not user_id:
        raise AudioGenerationError("Authenticated account ownership is required for audio output.")
    key = os.getenv("HIFIELD_ELEVENLABS_API_KEY", "")
    if not key:
        raise AudioGenerationError("Set HIFIELD_ELEVENLABS_API_KEY to enable sound-effect generation.")
    if not 0.5 <= duration_seconds <= 30:
        raise AudioGenerationError("Sound-effect duration must be between 0.5 and 30 seconds.")
    payload = {"text": prompt.strip(), "duration_seconds": duration_seconds, "loop": loop, "model_id": "eleven_text_to_sound_v3", "prompt_influence": 0.5}
    request = urllib.request.Request("https://api.elevenlabs.io/v1/sound-generation?output_format=mp3_44100_128", data=json.dumps(payload).encode(), headers={"xi-api-key": key, "Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            audio = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise AudioGenerationError(f"ElevenLabs returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise AudioGenerationError(f"Could not reach ElevenLabs: {exc}") from exc
    return _save_audio(audio, ".mp3", "elevenlabs", "eleven_text_to_sound_v3", prompt, user_id, "sound_effect_generation")
