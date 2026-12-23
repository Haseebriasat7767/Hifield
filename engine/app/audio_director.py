"""LLM-directed, shot-aware soundtrack cue planning."""
from __future__ import annotations
import json
from .providers import get_provider

SYSTEM = """You are Hifield's film sound supervisor and music editor.
Create an actionable soundtrack cue sheet from the supplied locked picture plan.
Respect scene chronology, action, dialogue, emotional turns, geography and edit rhythm.
Do not invent dialogue. Keep sound purposeful and avoid wall-to-wall music.
Use music cues for score beds, transitions and emotional shifts; use sfx cues for
diegetic effects, Foley, ambience and designed transitions. Avoid music over dialogue
when it harms intelligibility. Use exact scene_id and shot_id values from input.
Return JSON only with keys: overall_mix_notes (array), cues (array).
Each cue: cue_id, kind ('music'|'sfx'|'ambience'), scene_id, shot_id (or null),
start_offset_seconds (number relative to shot start; 0 if scene-level),
duration_seconds (number), prompt (provider-ready, no copyrighted artist/style imitation),
mix_role, volume_percent (0-100), fade_in_seconds, fade_out_seconds,
dialogue_ducking (boolean), loop (boolean), rationale.
Limit to 3 cues per shot and 40 total. Music should be instrumental.
"""

def build_audio_direction(plan_jobs: list[dict]) -> dict:
    shots=[]
    for row in plan_jobs:
        payload=row.get("payload") or {}
        shot=payload.get("shot") or {}
        if not shot: continue
        shots.append({
            "scene_id":payload.get("scene_id") or shot.get("scene_id"),
            "shot_id":shot.get("shot_id"),
            "duration_seconds":shot.get("duration_seconds",5),
            "action":shot.get("action_and_performance",""),
            "dialogue_sync":shot.get("dialogue_sync",""),
            "visual_prompt":shot.get("generation_prompt",""),
            "existing_audio_cues":shot.get("audio_cues",[]),
            "order":shot.get("order",0),
        })
    if not shots:
        raise ValueError("No planned shots are available for soundtrack direction.")
    prompt=("Create a production-ready soundtrack cue sheet for this ordered shot list. "
            "Return only JSON and use exact IDs. Keep cue durations within the relevant shot "
            "or explicitly explain overlaps in rationale. Do not create assets or claim audio "
            "has been generated.\n\nSHOT LIST:\n"+json.dumps(shots,ensure_ascii=False,indent=2))
    result=get_provider().generate_json(SYSTEM,prompt)
    if not isinstance(result,dict) or not isinstance(result.get("cues"),list):
        raise ValueError("Audio director returned an invalid cue sheet.")
    valid={(x["scene_id"],x["shot_id"]):x for x in shots}
    cues=[]
    for i,cue in enumerate(result["cues"][:40]):
        if not isinstance(cue,dict): continue
        kind=str(cue.get("kind","sfx")).lower()
        if kind not in {"music","sfx","ambience"}: kind="sfx"
        scene=str(cue.get("scene_id",""))
        shot_id=cue.get("shot_id")
        if shot_id is not None and (scene,str(shot_id)) not in valid: continue
        shot=valid.get((scene,str(shot_id))) if shot_id is not None else None
        try: start=max(0,float(cue.get("start_offset_seconds",0)))
        except (TypeError,ValueError): start=0
        try: duration=float(cue.get("duration_seconds",shot["duration_seconds"] if shot else 10))
        except (TypeError,ValueError): duration=5
        max_duration=float(shot.get("duration_seconds",30)) if shot else 180
        if shot:
            start=min(start,max(0,max_duration-0.5))
            duration=max(.5,min(duration,max(.5,max_duration-start)))
        else:
            duration=max(.5,min(duration,180))
        try: volume=max(0,min(100,float(cue.get("volume_percent",35 if kind=="music" else 75))))
        except (TypeError,ValueError): volume=35 if kind=="music" else 75
        try: fade_in=max(0,min(30,float(cue.get("fade_in_seconds",1 if kind=="music" else 0))))
        except (TypeError,ValueError): fade_in=0
        try: fade_out=max(0,min(30,float(cue.get("fade_out_seconds",1 if kind=="music" else 0))))
        except (TypeError,ValueError): fade_out=0
        prompt_text=str(cue.get("prompt","")).strip()[:2000]
        if len(prompt_text)<8: continue
        cues.append({
            "cue_id":str(cue.get("cue_id") or f"AUD-{i+1:03d}"),
            "kind":kind,"scene_id":scene,"shot_id":shot_id,
            "start_offset_seconds":start,"duration_seconds":duration,
            "prompt":prompt_text,"mix_role":str(cue.get("mix_role","foreground"))[:80],
            "volume_percent":volume,"fade_in_seconds":fade_in,"fade_out_seconds":fade_out,
            "dialogue_ducking":bool(cue.get("dialogue_ducking",kind=="music")),
            "loop":bool(cue.get("loop",kind=="ambience")),
            "rationale":str(cue.get("rationale",""))[:500],
        })
    if not cues:
        raise ValueError("Audio director returned no usable soundtrack cues.")
    return {"overall_mix_notes":[str(x)[:500] for x in result.get("overall_mix_notes",[])[:12]],
            "cues":cues,"cue_count":len(cues),"assets_generated":False}
