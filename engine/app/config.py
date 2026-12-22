import os
from dataclasses import dataclass
from dotenv import load_dotenv

load_dotenv()

@dataclass(frozen=True)
class Settings:
    provider: str = os.getenv("HIFIELD_PROVIDER", "openai_compatible")
    api_base: str = os.getenv("HIFIELD_API_BASE", "https://api.openai.com/v1").rstrip("/")
    api_key: str = os.getenv("HIFIELD_API_KEY", "")
    model: str = os.getenv("HIFIELD_MODEL", "")
    image_model: str = os.getenv("HIFIELD_IMAGE_MODEL", "gpt-image-1")
    media_dir: str = os.getenv("HIFIELD_MEDIA_DIR", "generated")
    video_api_base: str = os.getenv("HIFIELD_VIDEO_API_BASE", "https://api.replicate.com").rstrip("/")
    video_api_key: str = os.getenv("HIFIELD_VIDEO_API_KEY", "")
    video_model: str = os.getenv("HIFIELD_VIDEO_MODEL", "")
    video_dir: str = os.getenv("HIFIELD_VIDEO_DIR", "generated/videos")
    audio_model: str = os.getenv("HIFIELD_AUDIO_MODEL", "gpt-4o-mini-tts")
    request_timeout: int = int(os.getenv("HIFIELD_REQUEST_TIMEOUT", "120"))
    max_output_tokens: int = int(os.getenv("HIFIELD_MAX_OUTPUT_TOKENS", "6000"))
    cors_origins: tuple[str, ...] = tuple(
        item.strip() for item in os.getenv("HIFIELD_CORS_ORIGINS", "http://localhost:5173").split(",") if item.strip()
    )

settings = Settings()
