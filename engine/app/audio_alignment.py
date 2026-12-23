"""Audio-to-word alignment adapter and audio-driven facial animation.

Uses an OpenAI-compatible transcription endpoint with word timestamp output.
No audio is stored remotely by Hifield beyond the configured provider request.
"""
from __future__ import annotations
import json, re, urllib.error, urllib.request, uuid
from pathlib import Path
from typing import Any
from .config import settings

class AudioAlignmentError(RuntimeError):
    pass

def _audio_file(audio_url: str) -> Path:
    if not audio_url.startswith("/media/audio/") or ".." in audio_url or "\\" in audio_url:
        raise ValueError("Audio must be a Hifield-generated local /media/audio/ asset URL.")
    name=audio_url.rsplit("/",1)[-1]
    if not re.fullmatch(r"[a-f0-9]{32}\.mp3",name):
        raise ValueError("Unsupported audio asset path.")
    root=(Path(__file__).resolve().parent.parent / settings.media_dir / "audio").resolve()
    path=(root/name).resolve()
    if path.parent != root or not path.is_file():
        raise FileNotFoundError("Audio asset was not found in this project engine.")
    return path

def transcribe_word_timestamps(audio_url: str) -> dict[str, Any]:
    if not settings.api_key:
        raise AudioAlignmentError("Audio alignment requires HIFIELD_API_KEY.")
    path=_audio_file(audio_url)
    boundary="----HifieldAudio"+uuid.uuid4().hex
    fields={"model":"whisper-1","response_format":"verbose_json","timestamp_granularities[]":"word"}
    chunks=[]
    for key,value in fields.items():
        chunks.extend([f"--{boundary}\r\n".encode(),f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode(),value.encode(),b"\r\n"])
    chunks.extend([f"--{boundary}\r\n".encode(),f'Content-Disposition: form-data; name="file"; filename="{path.name}"\r\n'.encode(),b"Content-Type: audio/mpeg\r\n\r\n",path.read_bytes(),b"\r\n",f"--{boundary}--\r\n".encode()])
    req=urllib.request.Request(f"{settings.api_base}/audio/transcriptions",data=b"".join(chunks),headers={"Authorization":f"Bearer {settings.api_key}","Content-Type":f"multipart/form-data; boundary={boundary}"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=settings.request_timeout) as response:
            payload=json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail=exc.read().decode("utf-8",errors="replace")[:1000]
        raise AudioAlignmentError(f"Transcription/alignment provider returned HTTP {exc.code}: {detail}") from exc
    except (urllib.error.URLError,TimeoutError) as exc:
        raise AudioAlignmentError(f"Could not reach audio alignment provider: {exc}") from exc
    words=payload.get("words") or []
    if not words:
        raise AudioAlignmentError("Provider returned no word timestamps. Ensure verbose_json word timestamp support is available.")
    clean=[]
    for item in words:
        try:
            start=float(item["start"]); end=float(item["end"]); word=str(item["word"]).strip()
        except (KeyError,TypeError,ValueError):
            continue
        if word and start>=0 and end>start:
            clean.append({"word":word,"start":start,"end":end})
    if not clean:
        raise AudioAlignmentError("No valid timed words were returned.")
    return {"text":str(payload.get("text","")).strip(),"words":clean,"duration_seconds":max(w["end"] for w in clean),"language":payload.get("language")}

def _viseme_for_word(word: str) -> str:
    letters=re.sub(r"[^a-z]","",word.lower())
    if not letters:return "neutral"
    # Coarse phoneme-to-viseme mapping. Word timing comes from audio; intra-word
    # articulation remains an estimated grapheme distribution.
    if letters[0] in "bmp":return "closed"
    if letters[0] in "fv":return "teeth"
    if letters[0] in "ou":return "round"
    if letters[0] in "aie":return "wide"
    return "open"

def build_audio_aligned_animation(project_id: str, character_name: str, audio_url: str,
                                  fps: int=24, emotion: str="neutral", delivery: str="natural", aligned_data: dict[str,Any] | None=None) -> dict[str,Any]:
    aligned=aligned_data or transcribe_word_timestamps(audio_url)
    words=aligned["words"]
    duration=max(aligned["duration_seconds"],0.1)
    if delivery not in {"whisper","natural","restrained","projected","shout","singing","urgent"}:
        raise ValueError("Unsupported audio-aligned delivery preset.")
    delivery_gain={"whisper":0.68,"natural":1.0,"restrained":0.82,"projected":1.12,"shout":1.25,"singing":0.92,"urgent":1.12}[delivery]
    frame_count=min(int(duration*fps)+1,3601)
    keyframes=[]
    for frame in range(frame_count):
        sec=frame/fps
        current=next((w for w in words if w["start"]<=sec<=w["end"]),None)
        vis=_viseme_for_word(current["word"]) if current else "neutral"
        channels={"jaw_open":0.0,"mouth_wide":0.0,"mouth_round":0.0,"mouth_closed":0.0,"teeth_show":0.0}
        if vis=="closed":channels["mouth_closed"]=0.88*delivery_gain
        elif vis=="teeth":channels.update({"jaw_open":0.18*delivery_gain,"teeth_show":0.8})
        elif vis=="round":channels.update({"jaw_open":0.42*delivery_gain,"mouth_round":0.85})
        elif vis=="wide":channels.update({"jaw_open":0.35*delivery_gain,"mouth_wide":0.85})
        elif vis=="open":channels["jaw_open"]=0.55*delivery_gain
        # The transcription timestamps are audio-derived; viseme shape within a
        # word is a simplified estimate until phoneme-level forced alignment.
        channels["smile"]=0.45 if emotion=="happy" else 0.0
        channels["frown"]=0.45 if emotion in {"sad","angry"} else 0.0
        channels["brow_raise"]=0.55 if emotion in {"surprised","fearful"} else (0.35 if emotion=="happy" else 0.0)
        blink_period=max(12,int(fps*4)); phase=frame%blink_period
        blink=0.85 if frame>0 and phase in (blink_period-2,blink_period-1) else (0.35 if frame>0 and phase==blink_period-3 else 0.0)
        channels["blink.L"]=blink;channels["blink.R"]=blink
        keyframes.append({"frame":frame,"time_seconds":round(sec,4),"viseme":vis,"word":current["word"] if current else None,"channels":channels})
    return {
        "format":"hifield_audio_aligned_facial_animation_v1","animation_id":uuid.uuid4().hex,
        "project_id":project_id,"character_name":character_name,"dialogue":aligned["text"],
        "language":aligned.get("language"),"audio_url":audio_url,"duration_seconds":duration,"fps":fps,
        "emotion":emotion,"delivery":delivery,"timing_method":"audio_word_timestamps_with_estimated_intra_word_visemes",
        "aligned_words":words,"keyframes":keyframes,"keyframe_count":len(keyframes),
        "limitations":["Word boundaries are aligned to audio; mouth shapes inside each word are approximated, not phoneme-level forced alignment.","Emotion is a user-selected artistic preset, not inferred from vocal prosody.","Requires provider support for verbose_json word timestamps and an API key."],
    }
