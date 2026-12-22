from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pathlib import Path
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .schemas import StoryPackageRequest, StudioTaskRequest, GenerationResult, ImageGenerationRequest
from .media import generate_image, MediaProviderError
from .video import submit_video_job, refresh_video_job, VideoProviderError
from .schemas import VideoGenerationRequest, VideoJobStatusRequest, SpeechGenerationRequest
from .audio import generate_speech, AudioProviderError
from .creative_engine import build_story_package
from .providers import EngineConfigurationError, ModelProviderError
from .workflows import run_studio_task
from .render import submit_render, get_render_status, retry_render, start_render_worker, RenderError
from .render_schemas import RenderRequest

app = FastAPI(
    title="Hifield Engine API",
    version="0.1.0",
    description="Hifield's provider-independent creative orchestration API."
)
MEDIA_PATH = Path(__file__).resolve().parent.parent / settings.media_dir
MEDIA_PATH.mkdir(parents=True, exist_ok=True)
app.mount("/media", StaticFiles(directory=str(MEDIA_PATH)), name="media")

@app.on_event("startup")
def start_background_workers():
    start_render_worker()


app.add_middleware(
    CORSMiddleware,
    allow_origins=list(settings.cors_origins),
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)

@app.get("/health")
def health():
    return {
        "status": "ok",
        "engine": "hifield",
        "provider_configured": bool(settings.api_key and settings.model),
        "image_provider_configured": bool(settings.api_key and settings.image_model),
        "video_provider_configured": bool(settings.video_api_key and settings.video_model),
        "audio_provider_configured": bool(settings.api_key and settings.audio_model),
        "render_engine": "ffmpeg",
        "ffmpeg_configured": __import__("shutil").which(settings.ffmpeg_path) is not None or Path(settings.ffmpeg_path).is_file(),
        "provider_adapter": settings.provider,
    }

@app.post("/api/v1/story/package", response_model=GenerationResult)
def create_story_package(request: StoryPackageRequest):
    try:
        content = build_story_package(request.model_dump())
        return GenerationResult(
            provider=settings.provider,
            model=settings.model,
            generation_type="story_package",
            content=content,
        )
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Unexpected creative engine failure.") from exc

@app.post("/api/v1/studio/run", response_model=GenerationResult)
def run_studio_workflow(request: StudioTaskRequest):
    """Run one structured creative workflow through Hifield's orchestration layer."""
    try:
        content = run_studio_task(
            request.task,
            request.brief.model_dump(),
            request.context,
        )
        return GenerationResult(
            provider=settings.provider,
            model=settings.model,
            generation_type=request.task,
            content=content,
        )
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except ModelProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Unexpected creative engine failure.") from exc


@app.post("/api/v1/media/images")
def create_image(request: ImageGenerationRequest):
    try:
        return generate_image(request.prompt, request.size, request.quality)
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except MediaProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/media/videos")
def create_video(request: VideoGenerationRequest):
    try:
        return submit_video_job(request.model_dump())
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except VideoProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

@app.post("/api/v1/media/videos/status")
def video_status(request: VideoJobStatusRequest):
    try:
        return refresh_video_job(request.job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Video job not found.") from exc
    except VideoProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/media/speech")
def create_speech(request: SpeechGenerationRequest):
    try:
        return generate_speech(request.text, request.voice, request.instructions)
    except EngineConfigurationError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except AudioProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.post("/api/v1/render")
def create_render(request: RenderRequest):
    try:
        return submit_render(request.model_dump(), request.title, request.width, request.height, request.fps)
    except RenderError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/v1/render/{job_id}")
def render_status(job_id: str):
    try:
        return get_render_status(job_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Render job not found.") from exc


@app.post("/api/v1/render/{job_id}/retry")
def retry_render_job(job_id: str):
    try:
        return retry_render(job_id)
    except RenderError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail="Render job not found.") from exc
