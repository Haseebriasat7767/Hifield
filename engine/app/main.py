from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .schemas import StoryPackageRequest, StudioTaskRequest, GenerationResult
from .creative_engine import build_story_package
from .providers import EngineConfigurationError, ModelProviderError
from .workflows import run_studio_task

app = FastAPI(
    title="Hifield Engine API",
    version="0.1.0",
    description="Hifield's provider-independent creative orchestration API."
)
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
