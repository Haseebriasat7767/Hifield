"""Authenticated plan-scoped routes for generative music and sound design."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
import json, time, uuid
from .platform_services import current_user, db, _account_plan_jobs
from .audio_generation import generate_music, generate_sound_effect, AudioGenerationError

router = APIRouter(prefix="/api/v1/platform/pipeline/plans", tags=["audio-generation"])

class AudioGenerateRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    duration_seconds: int = Field(default=30, ge=1, le=180)
    start: float = Field(default=0, ge=0, le=86400)
    volume: float = Field(default=35, ge=0, le=100)
    fade_in: float = Field(default=1, ge=0, le=30)
    fade_out: float = Field(default=2, ge=0, le=30)

class SfxGenerateRequest(BaseModel):
    prompt: str = Field(min_length=8, max_length=4000)
    duration_seconds: float = Field(default=5, ge=0.5, le=30)
    start: float = Field(default=0, ge=0, le=86400)
    volume: float = Field(default=80, ge=0, le=100)
    loop: bool = False

def _save(plan_id, user_id, kind, generated, data):
    asset = {
        **generated, "label": data.prompt[:90], "start": data.start,
        "duration": generated.get("duration_seconds") or data.duration_seconds,
        "volume": data.volume, "fade_in": getattr(data, "fade_in", 0),
        "fade_out": getattr(data, "fade_out", 0), "kind": kind,
    }
    with db() as conn:
        conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                     (asset["id"], user_id, plan_id, kind, json.dumps(asset), time.time()))
    return asset

@router.post("/{plan_id}/generate-music", status_code=201)
def create_plan_music(plan_id: str, data: AudioGenerateRequest, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        generated = generate_music(data.prompt, data.duration_seconds, user["id"])
        asset = _save(plan_id, user["id"], "music", generated, data)
        return {"plan_id": plan_id, "asset": asset, "saved": True}
    except AudioGenerationError as exc:
        raise HTTPException(502 if "HTTP" in str(exc) else 503, str(exc)) from exc

@router.post("/{plan_id}/generate-sfx", status_code=201)
def create_plan_sfx(plan_id: str, data: SfxGenerateRequest, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        generated = generate_sound_effect(data.prompt, data.duration_seconds, data.loop, user["id"])
        asset = _save(plan_id, user["id"], "sfx", generated, data)
        return {"plan_id": plan_id, "asset": asset, "saved": True}
    except AudioGenerationError as exc:
        raise HTTPException(502 if "HTTP" in str(exc) else 503, str(exc)) from exc
