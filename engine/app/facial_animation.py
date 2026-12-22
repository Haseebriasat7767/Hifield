"""Deterministic dialogue-to-viseme animation planner.

Timing is an estimate from text length and punctuation, not phoneme forced alignment.
Use generated speech/audio alignment downstream for production-accurate lip sync.
"""
from __future__ import annotations
import re, uuid
from typing import Any

FORMAT = "hifield_facial_animation_v1"

def _viseme(char: str) -> str:
    c = char.lower()
    if c in "bmp": return "closed"
    if c in "fv": return "teeth"
    if c in "ou wq": return "round"
    if c in "aiey": return "wide"
    if c in "th": return "tongue"
    return "open" if c in "c d g k n r s x z" else "neutral"

def _mouth(viseme: str, intensity: float) -> dict[str, float]:
    values = {
        "neutral": (0.0,0.0,0.0,0.0,0.0),
        "closed": (0.03,0.0,0.0,1.0,0.0),
        "teeth": (0.16,0.35,0.0,0.0,0.75),
        "round": (0.48,0.0,0.9,0.0,0.0),
        "wide": (0.42,0.95,0.0,0.0,0.0),
        "tongue": (0.28,0.15,0.0,0.0,0.2),
        "open": (0.62,0.12,0.0,0.0,0.0),
    }[viseme]
    return {k: round(v*intensity,3) for k,v in zip(("jaw_open","mouth_wide","mouth_round","mouth_closed","teeth_show"),values)}

def generate_facial_animation(project_id: str, character_name: str, dialogue: str,
                              duration_seconds: float=4.0, fps: int=12,
                              emotion: str="neutral", delivery: str="natural") -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(project_id or "")):
        raise ValueError("Invalid project identifier.")
    if not character_name.strip() or len(character_name)>120:
        raise ValueError("Character name must be 1–120 characters.")
    dialogue=dialogue.strip()
    if not dialogue or len(dialogue)>4000:
        raise ValueError("Dialogue must contain 1–4000 characters.")
    if not 0.5 <= float(duration_seconds) <= 120:
        raise ValueError("Duration must be between 0.5 and 120 seconds.")
    if fps not in (12,24,30):
        raise ValueError("FPS must be 12, 24 or 30.")
    if emotion not in {"neutral","happy","sad","angry","fearful","surprised"}:
        raise ValueError("Unsupported expression preset.")
    if delivery not in {"whisper","natural","projected","shout","singing"}:
        raise ValueError("Unsupported delivery style.")

    words=list(re.finditer(r"[A-Za-z0-9']+|[,;:.!?]",dialogue))
    if not words: raise ValueError("No animatable dialogue tokens found.")
    pause={" ,":0.10,",":0.10,";":0.16,":":0.14,".":0.24,"!":0.22,"?":0.22}
    pause_total=sum(pause.get(m.group(),0) for m in words)
    spoken_total=max(0.2,float(duration_seconds)-pause_total)
    letters=sum(len(m.group()) for m in words if m.group()[0].isalnum()) or 1
    t=0.0; events=[]
    for match in words:
        token=match.group()
        if token in pause:
            t += pause[token]
            continue
        span=spoken_total*len(token)/letters
        chars=list(token)
        weights=[1.25 if ch.lower() in "aeiou" else 0.75 for ch in chars]
        total=sum(weights)
        for ch,w in zip(chars,weights):
            dt=span*w/total
            events.append((t,t+dt,_viseme(ch)))
            t+=dt

    frame_count=min(int(round(duration_seconds*fps))+1,3601)
    expression={
        "neutral":(0.0,0.0,0.0,0.12),
        "happy":(0.58,0.16,0.18,0.16),
        "sad":(-0.30,0.28,0.05,0.08),
        "angry":(-0.35,0.62,0.10,0.08),
        "fearful":(-0.12,0.72,0.35,0.10),
        "surprised":(0.05,0.82,0.65,0.07),
    }[emotion]
    smile,brow,jaw_bias,blink_rate=expression
    delivery_gain={"whisper":0.68,"natural":1.0,"projected":1.12,"shout":1.28,"singing":0.92}[delivery]
    keyframes=[]
    for frame in range(frame_count):
        sec=frame/fps
        active=next((e for e in events if e[0] <= sec < e[1]),None)
        vis=active[2] if active else "neutral"
        local=1.0
        if active:
            phase=(sec-active[0])/max(0.001,active[1]-active[0])
            local=min(1.0,0.35+min(phase,1-phase)*2.6)
        mouth=_mouth(vis,local*delivery_gain)
        # Jaw bias is kept modest so expression does not swamp speech articulation.
        mouth["jaw_open"]=round(min(1.0,max(0.0,mouth["jaw_open"]+jaw_bias*0.18)),3)
        blink_period=max(12,int(fps*4))
        blink_phase=frame % blink_period
        blink=0.85 if frame>0 and blink_phase in (blink_period-2,blink_period-1) else (0.35 if frame>0 and blink_phase==blink_period-3 else 0.0)
        keyframes.append({
            "frame":frame,"time_seconds":round(sec,4),"viseme":vis,
            "channels":{
                **mouth,"smile":max(0.0,smile),"frown":max(0.0,-smile),"brow_raise":brow,
                "blink.L":blink,"blink.R":blink,
            }
        })
    return {
        "format":FORMAT,"animation_id":uuid.uuid4().hex,"project_id":project_id,
        "character_name":character_name,"dialogue":dialogue,
        "duration_seconds":float(duration_seconds),"fps":fps,
        "emotion":emotion,"delivery":delivery,
        "timing_method":"estimated_grapheme_timing",
        "keyframes":keyframes,"keyframe_count":len(keyframes),
        "viseme_events":[{"start":round(a,4),"end":round(b,4),"viseme":v} for a,b,v in events],
        "limitations":[
            "Lip timing is estimated from text and requested duration; it is not aligned to recorded speech audio.",
            "Visemes are simplified mouth-shape controls, not a complete phoneme set or language-independent phonetic analysis.",
            "Facial expression presets are artistic controls, not emotion recognition.",
            "A character mesh must contain matching shape keys and eye blink controls for Blender playback.",
        ],
    }
