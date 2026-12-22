"""Multi-actor choreography, dialogue timing and camera-aware blocking.

Coordinates are Hifield Y-up metres; camera framing metadata is a planning aid,
not a camera solver or collision-aware stage simulator.
"""
from __future__ import annotations
import math, re, uuid
from typing import Any
from .action_blocking import generate_action_blocking

def build_choreography(project_id: str, actors: list[dict[str,Any]], dialogue: list[dict[str,Any]],
                       camera: dict[str,Any], fps: int=24) -> dict[str,Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}",project_id or ""): raise ValueError("Invalid project id.")
    if not 2 <= len(actors) <= 4: raise ValueError("Choreography requires 2–4 actors.")
    if fps not in (12,24,30): raise ValueError("FPS must be 12, 24 or 30.")
    names=[str(a.get("name","")).strip() for a in actors]
    if any(not n or len(n)>120 for n in names) or len({n.casefold() for n in names})!=len(names):
        raise ValueError("Actor names must be unique and non-empty.")
    if len(dialogue)>40: raise ValueError("Maximum 40 timed dialogue cues.")
    known={n.casefold():n for n in names}; cues=[]; total=0.0
    for cue in dialogue:
        speaker=str(cue.get("speaker","")).casefold()
        if speaker not in known: raise ValueError("Every dialogue speaker must match an actor name.")
        start=float(cue.get("start_seconds",0)); duration=float(cue.get("duration_seconds",2))
        if start<0 or not 0.1<=duration<=60: raise ValueError("Dialogue timing is outside allowed bounds.")
        end=start+duration; total=max(total,end)
        cues.append({"speaker":known[speaker],"start_seconds":start,"end_seconds":end,
                     "text":str(cue.get("text",""))[:1000],"listener":cue.get("listener")})
    camera_type=str(camera.get("shot_type","two_shot"))
    if camera_type not in {"two_shot","wide","medium","close_up","over_shoulder"}: raise ValueError("Unsupported camera shot type.")
    focal=max(18.0,min(135.0,float(camera.get("focal_length_mm",50))))
    camera_distance=max(1.0,min(30.0,float(camera.get("distance_metres",6))))
    actor_tracks=[]
    for actor in actors:
        name=str(actor["name"]).strip()
        x=max(-10.0,min(10.0,float(actor.get("stage_x",0))))
        z=max(-10.0,min(10.0,float(actor.get("stage_z",0))))
        face=float(actor.get("facing_degrees",0))
        segments=actor.get("segments") or [{"action":"idle","duration_seconds":max(2.0,total or 2.0)}]
        track=generate_action_blocking(project_id,name,segments,fps)
        for frame in track["keyframes"]:
            local=frame["root_translation"]
            frame["root_translation"]=[round(x+local[0],4),round(local[1],4),round(z+local[2],4)]
            frame["root_rotation_euler"]=[0.0,math.radians(face)+frame["root_rotation_euler"][1],0.0]
            frame["stage_position"]={"x":x+local[0],"z":z+local[2]}
            frame["gaze_target"]="camera"
            for cue in cues:
                if cue["start_seconds"] <= frame["time_seconds"] < cue["end_seconds"]:
                    if cue["speaker"]==name:
                        frame["dialogue_state"]="speaking"; frame["gaze_target"]=cue.get("listener") or "camera"
                    elif cue.get("listener") and str(cue["listener"]).casefold()==name.casefold():
                        frame["dialogue_state"]="listening"; frame["gaze_target"]=cue["speaker"]
        actor_tracks.append({"character_name":name,"initial_stage_position":{"x":x,"z":z},
                             "initial_facing_degrees":face,"animation_id":track["animation_id"],
                             "duration_seconds":track["duration_seconds"],"keyframe_count":track["keyframe_count"],
                             "segments":track["segments"],"keyframes":track["keyframes"]})
        total=max(total,track["duration_seconds"])
    # Framing hints from the blocking footprint; no automatic camera movement is authored.
    xs=[a["initial_stage_position"]["x"] for a in actor_tracks]
    zs=[a["initial_stage_position"]["z"] for a in actor_tracks]
    span=max(xs)-min(xs) if xs else 0
    framing={"shot_type":camera_type,"focal_length_mm":focal,"camera_distance_metres":camera_distance,
             "suggested_center_x":round((min(xs)+max(xs))/2,3),"suggested_center_z":round((min(zs)+max(zs))/2,3),
             "horizontal_stage_span_metres":round(span,3),
             "framing_note":"Keep all speaking and listening actors inside the safe frame; verify lens, height and eyelines in the target scene."}
    return {"format":"hifield_multi_character_choreography_v1","choreography_id":uuid.uuid4().hex,
      "project_id":project_id,"fps":fps,"duration_seconds":round(total,3),"actors":actor_tracks,
      "dialogue_cues":cues,"camera_staging":framing,
      "interaction_events":[{"time_seconds":c["start_seconds"],"type":"dialogue_exchange","speaker":c["speaker"],"listener":c.get("listener")} for c in cues],
      "blender_script_url":"https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_choreography.py",
      "limitations":["Actors are planned as separate tracks; there is no collision avoidance, shared inverse-kinematics solver or contact simulation.","Dialogue timing marks speaking/listening and gaze targets; it does not generate voice, lip-sync or reactive facial acting.","Camera-aware staging provides framing hints from initial actor positions, not automatic camera tracking, lens distortion or live viewport evaluation.","Actions within each actor track play sequentially; simultaneous multi-limb actions and precise overlapping choreography need a dedicated motion graph."]}
