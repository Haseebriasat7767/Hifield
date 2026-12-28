"""Authenticated plan-scoped routes for generative music and sound design."""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
import json, time, uuid
from .platform_services import current_user, db, _account_plan_jobs, _supabase_platform_data_enabled, _save_plan_record, _list_plan_records
from .audio_generation import generate_music, generate_sound_effect, AudioGenerationError
from .audio_director import build_audio_direction

router = APIRouter(prefix="/pipeline/plans", tags=["audio-generation"])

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
    fade_in: float = Field(default=0, ge=0, le=30)
    fade_out: float = Field(default=0, ge=0, le=30)

def _save(plan_id, user_id, kind, generated, data):
    asset = {
        **generated, "label": data.prompt[:90], "start": data.start,
        "duration": generated.get("duration_seconds") or data.duration_seconds,
        "volume": data.volume, "fade_in": getattr(data, "fade_in", 0),
        "fade_out": getattr(data, "fade_out", 0), "kind": kind,
    }
    if _supabase_platform_data_enabled():
        artifact_type = "music_asset" if kind == "music" else "sfx_asset"
        _save_plan_record(user_id, plan_id, artifact_type, asset["id"], asset, "active", time.time())
    else:
        with db() as conn:
            conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                         (asset["id"], user_id, plan_id, kind, json.dumps(asset), time.time()))
    response_asset = dict(asset)
    if str(response_asset.get("url", "")).startswith("supabase-object://"):
        from .supabase_storage import create_signed_download_url_for_key
        key = response_asset["url"][len("supabase-object://"):]
        response_asset["storage_ref"] = response_asset["url"]
        response_asset["url"] = create_signed_download_url_for_key(key, expires_in=300)
    return response_asset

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


@router.post("/{plan_id}/audio-direction", status_code=201)
def create_audio_direction(plan_id: str, user=Depends(current_user)):
    jobs = _account_plan_jobs(plan_id, user["id"])
    if not jobs:
        raise HTTPException(404, "Production plan not found for this account.")
    try:
        direction = build_audio_direction(jobs)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    # Convert shot-relative cues into a timeline position using the authoritative edit order.
    ordered = {}
    for row in jobs:
        payload = row.get("payload") or {}
        shot = payload.get("shot") or {}
        if shot.get("shot_id"):
            ordered[str(shot["shot_id"])] = shot
    sequence = next((row.get("payload", {}).get("assembly_sequence") for row in jobs
                     if row.get("payload", {}).get("assembly_sequence")), [])
    shot_order = [str(x.get("shot_id")) for x in sequence if isinstance(x, dict) and x.get("shot_id") in ordered]
    shot_order += [sid for sid in ordered if sid not in shot_order]
    offsets, cursor = {}, 0.0
    for sid in shot_order:
        offsets[sid] = cursor
        try: cursor += max(0.1, float(ordered[sid].get("duration_seconds", 5)))
        except (TypeError, ValueError): cursor += 5
    for cue in direction["cues"]:
        cue["timeline_start_seconds"] = round(offsets.get(str(cue.get("shot_id")), 0) + cue["start_offset_seconds"], 3)
    saved = {"id": uuid.uuid4().hex, "kind": "audio_direction", **direction}
    now = time.time()
    if _supabase_platform_data_enabled():
        _save_plan_record(user["id"], plan_id, "audio_direction", saved["id"], saved, "saved", now)
    else:
        with db() as conn:
            conn.execute("DELETE FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='audio_direction'",
                         (user["id"], plan_id))
            conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                         (saved["id"], user["id"], plan_id, "audio_direction",
                          json.dumps(saved), now))
    return {"plan_id": plan_id, **direction, "cues": direction["cues"],
            "note": "This is an AI-directed cue sheet, not generated audio. Review cues and generate the selected music or effects."}


@router.get("/{plan_id}/audio-direction")
def get_audio_direction(plan_id: str, user=Depends(current_user)):
    if not _account_plan_jobs(plan_id, user["id"]):
        raise HTTPException(404, "Production plan not found for this account.")
    if _supabase_platform_data_enabled():
        records = _list_plan_records(user["id"], plan_id, "audio_direction")
        row = records[-1] if records else None
        direction = row.get("payload") if row else None
    else:
        with db() as conn:
            row = conn.execute("SELECT asset_json FROM plan_audio_assets WHERE user_id=? AND plan_id=? AND kind='audio_direction' ORDER BY created_at DESC LIMIT 1",
                               (user["id"], plan_id)).fetchone()
        direction = json.loads(row["asset_json"]) if row else None
    return {"plan_id": plan_id, "direction": direction}
