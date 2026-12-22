"""Procedural action and scene-blocking planner for Hifield humanoid rigs.

Produces deterministic local bone channels and root motion. This is an animation
planning bridge, not an IK solver or physically simulated locomotion system.
"""
from __future__ import annotations
import math, re, uuid
from typing import Any

ACTIONS = {"idle", "walk", "run", "stop", "turn", "sit", "stand", "reach", "point", "wave"}
def _smooth(t: float) -> float:
    t=max(0.0,min(1.0,t)); return t*t*(3.0-2.0*t)

def generate_action_blocking(project_id: str, character_name: str, segments: list[dict[str, Any]], fps: int=24) -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", project_id or ""): raise ValueError("Invalid project id.")
    if not 1 <= len(segments) <= 12: raise ValueError("Provide between 1 and 12 action segments.")
    if fps not in (12,24,30): raise ValueError("FPS must be 12, 24 or 30.")
    normalized=[]; cursor=0.0
    for raw in segments:
        action=str(raw.get("action","idle")).lower()
        if action not in ACTIONS: raise ValueError(f"Unsupported action: {action}")
        duration=float(raw.get("duration_seconds",2.0))
        if not 0.25 <= duration <= 30: raise ValueError("Each action duration must be 0.25–30 seconds.")
        normalized.append({"action":action,"start":cursor,"end":cursor+duration,"duration":duration,
                           "intensity":max(0.0,min(1.5,float(raw.get("intensity",0.8)))),
                           "angle_degrees":max(-180.0,min(180.0,float(raw.get("angle_degrees",90.0)))),
                           "distance_metres":max(-5.0,min(5.0,float(raw.get("distance_metres",1.0))))})
        cursor += duration
    total=cursor; frames=[]; count=int(math.ceil(total*fps))+1
    for index in range(count):
        t=min(total,index/fps)
        seg=next((x for x in normalized if x["start"] <= t < x["end"]),normalized[-1])
        u=max(0.0,min(1.0,(t-seg["start"])/seg["duration"])); phase=u*2*math.pi
        fade=min(1.0,_smooth(min(1.0,u/0.12)),_smooth(min(1.0,(1-u)/0.12)))
        a=seg["action"]; k=seg["intensity"]*fade
        bones={name:[0.0,0.0,0.0] for name in ("pelvis","spine","head","upper_arm.L","upper_arm.R","forearm.L","forearm.R","thigh.L","thigh.R","shin.L","shin.R","foot.L","foot.R")}
        root=[0.0,0.0,0.0]
        if a in ("walk","run","stop"):
            speed=1.0 if a!="run" else 1.8
            stride=math.sin(phase*(2.0 if a=="run" else 1.0))
            lift=max(0.0,math.cos(phase*(2.0 if a=="run" else 1.0)))
            bones["thigh.L"][0]=stride*0.48*k*speed; bones["thigh.R"][0]=-stride*0.48*k*speed
            bones["shin.L"][0]=lift*0.48*k; bones["shin.R"][0]=max(0.0,-math.cos(phase))*0.48*k
            bones["foot.L"][0]=-lift*0.18*k; bones["foot.R"][0]=-max(0.0,-math.cos(phase))*0.18*k
            bones["upper_arm.L"][0]=-stride*0.32*k; bones["upper_arm.R"][0]=stride*0.32*k
            bones["forearm.L"][0]=0.18*k; bones["forearm.R"][0]=0.18*k
            bones["pelvis"][2]=math.sin(phase*2)*0.035*k
            if a in ("walk","run"): root[2]=seg["distance_metres"]*_smooth(u)
            else:
                damp=1-_smooth(u); 
                for name in ("thigh.L","thigh.R","upper_arm.L","upper_arm.R"): bones[name]=[v*damp for v in bones[name]]
        elif a=="turn": root[1]=math.radians(seg["angle_degrees"])*_smooth(u)
        elif a=="sit":
            q=_smooth(u); root[1]=-0.38*q; bones["thigh.L"][0]=bones["thigh.R"][0]=0.95*q
            bones["shin.L"][0]=bones["shin.R"][0]=-0.75*q; bones["spine"][0]=-0.16*q
        elif a=="stand":
            q=1-_smooth(u); root[1]=-0.38*q; bones["thigh.L"][0]=bones["thigh.R"][0]=0.95*q
            bones["shin.L"][0]=bones["shin.R"][0]=-0.75*q; bones["spine"][0]=-0.16*q
        elif a in ("reach","point","wave"):
            q=_smooth(u); side="R"
            bones["upper_arm."+side][2]=(-0.95 if a=="reach" else -1.05)*q*k
            bones["upper_arm."+side][0]=(-0.35 if a=="reach" else -0.2)*q*k
            bones["forearm."+side][0]=(0.35 if a=="reach" else -0.25)*q*k
            if a=="wave": bones["forearm.R"][1]=math.sin(phase*2)*0.65*k
        # Softly blend from and toward a neutral pose at each action boundary.
        frames.append({"frame":index,"time_seconds":round(t,4),"action":a,"root_translation":root,
                       "root_rotation_euler":[0.0,root[1],0.0],"bone_rotation_euler":bones,
                       "contacts":{"left_foot":a in ("idle","stop","sit","stand"),"right_foot":a in ("idle","stop","sit","stand")}})
    return {"format":"hifield_action_blocking_v1","animation_id":uuid.uuid4().hex,"project_id":project_id,
      "character_name":str(character_name or "Hifield Character")[:120],"coordinate_system":{"up_axis":"Y","forward_axis":"Z","units":"metres"},
      "fps":fps,"duration_seconds":round(total,4),"segments":normalized,"keyframes":frames,"keyframe_count":len(frames),
      "blender_script_url":"https://raw.githubusercontent.com/Haseebriasat7767/Hifield/main/engine/tools/hifield_blender_action_blocking.py",
      "limitations":["Procedural pose primitives; no inverse kinematics, foot locking, collision detection or physical balance.","Walk/run are simplified cyclic limb poses with linear root travel, not production gait or terrain-aware locomotion.","Sit/stand use approximate joint rotations and root height; chair contact and body-weight transfer are not solved.","Multi-character blocking is represented by separate character tracks; this endpoint currently generates one actor track per request."]}
