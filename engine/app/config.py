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
    vision_model: str = os.getenv("HIFIELD_VISION_MODEL", "gpt-4o-mini")
    quality_vision_enabled: bool = os.getenv("HIFIELD_QUALITY_VISION_ENABLED", "false").lower() in ("1", "true", "yes")
    quality_vision_max_shots: int = max(0, min(40, int(os.getenv("HIFIELD_QUALITY_VISION_MAX_SHOTS", "20"))))
    media_dir: str = os.getenv("HIFIELD_MEDIA_DIR", "generated")
    meshy_api_key: str = os.getenv("HIFIELD_MESHY_API_KEY", "")
    meshy_model: str = os.getenv("HIFIELD_MESHY_MODEL", "meshy-t3-preview")
    meshy_texture_model: str = os.getenv("HIFIELD_MESHY_TEXTURE_MODEL", "meshy-7")
    video_api_base: str = os.getenv("HIFIELD_VIDEO_API_BASE", "https://api.replicate.com").rstrip("/")
    video_api_key: str = os.getenv("HIFIELD_VIDEO_API_KEY", "")
    video_model: str = os.getenv("HIFIELD_VIDEO_MODEL", "")
    video_repair_model: str = os.getenv("HIFIELD_VIDEO_REPAIR_MODEL", "kwaivgi/kling-v3-omni-video")
    video_dir: str = os.getenv("HIFIELD_VIDEO_DIR", "generated/videos")
    public_base_url: str = os.getenv("HIFIELD_PUBLIC_BASE_URL", "").rstrip("/")
    audio_model: str = os.getenv("HIFIELD_AUDIO_MODEL", "gpt-4o-mini-tts")
    ffmpeg_path: str = os.getenv("HIFIELD_FFMPEG_PATH", "ffmpeg")
    render_timeout: int = int(os.getenv("HIFIELD_RENDER_TIMEOUT", "3600"))
    render_preset: str = os.getenv("HIFIELD_RENDER_PRESET", "veryfast")
    render_crf: int = int(os.getenv("HIFIELD_RENDER_CRF", "23"))
    render_db: str = os.getenv("HIFIELD_RENDER_DB", "generated/renders/hifield_jobs.sqlite3")
    project_db: str = os.getenv("HIFIELD_PROJECT_DB", "generated/hifield_projects.sqlite3")
    render_poll_interval: float = float(os.getenv("HIFIELD_RENDER_POLL_INTERVAL", "1.0"))
    render_max_attempts: int = int(os.getenv("HIFIELD_RENDER_MAX_ATTEMPTS", "3"))
    request_timeout: int = int(os.getenv("HIFIELD_REQUEST_TIMEOUT", "120"))
    max_output_tokens: int = int(os.getenv("HIFIELD_MAX_OUTPUT_TOKENS", "6000"))
    tracking_model: str = os.getenv("HIFIELD_TRACKING_MODEL", "yolo11n.pt")
    pose_model: str = os.getenv("HIFIELD_POSE_MODEL", "yolo11n-pose.pt")
    cors_origins: tuple[str, ...] = tuple(
        item.strip() for item in os.getenv("HIFIELD_CORS_ORIGINS", "http://localhost:5173").split(",") if item.strip()
    )

settings = Settings()
