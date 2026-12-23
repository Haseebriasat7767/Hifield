"""Audio-led character performance direction from measured vocal dynamics.

Uses FFmpeg-decoded PCM energy and a lightweight autocorrelation pitch estimate.
It describes delivery dynamics (not psychological emotion) and creates actionable
head/gaze/gesture performance curves for Hifield's procedural humanoid rig.
"""
from __future__ import annotations
import math, statistics, subprocess, tempfile, wave, struct, uuid
from pathlib import Path
from typing import Any
from .audio_alignment import _audio_file, transcribe_word_timestamps

class PerformanceDirectorError(RuntimeError):
    pass

def _decode_pcm(path: Path) -> tuple[list[int], int]:
    try:
        with tempfile.TemporaryDirectory(prefix="hifield_perf_") as tmp:
            wav_path=Path(tmp)/"voice.wav"
            subprocess.run(["ffmpeg","-v","error","-y","-i",str(path),"-ac","1","-ar","16000","-sample_fmt","s16",str(wav_path)],check=True,capture_output=True,timeout=90)
            with wave.open(str(wav_path),"rb") as stream:
                if stream.getsampwidth()!=2: raise PerformanceDirectorError("Audio decoder did not produce 16-bit PCM.")
                rate=stream.getframerate(); raw=stream.readframes(stream.getnframes())
            count=len(raw)//2
            samples=list(struct.unpack("<"+"h"*count,raw)) if count else []
            if not samples: raise PerformanceDirectorError("Audio contains no decodable samples.")
            return samples,rate
    except FileNotFoundError as exc:
        raise PerformanceDirectorError("FFmpeg is required for vocal performance analysis.") from exc
    except subprocess.TimeoutExpired as exc:
        raise PerformanceDirectorError("Audio decoding timed out.") from exc
    except subprocess.CalledProcessError as exc:
        raise PerformanceDirectorError("FFmpeg could not decode the selected voice recording.") from exc

def _features(samples: list[int], rate: int, window_s: float=0.08) -> list[dict[str,float]]:
    size=max(512,int(rate*window_s)); result=[]
    for start in range(0,len(samples),size):
        frame=samples[start:start+size]
        if len(frame)<size//2: break
        rms=math.sqrt(sum(v*v for v in frame)/len(frame))/32768.0
        # Downsample for a bounded autocorrelation pitch estimate (80–320 Hz).
        stride=4; x=[v/32768.0 for v in frame[::stride]]
        pitch=0.0
        if len(x)>100 and rms>0.008:
            mean=sum(x)/len(x); x=[v-mean for v in x]
            lo=max(2,int((rate/stride)/320)); hi=min(len(x)//2,int((rate/stride)/80))
            best=0.0; best_lag=0
            for lag in range(lo,hi+1):
                corr=sum(x[i]*x[i-lag] for i in range(lag,len(x)))
                if corr>best: best,best_lag=corr,lag
            if best_lag: pitch=round((rate/stride)/best_lag,1)
        result.append({"time":start/rate,"rms":rms,"pitch_hz":pitch})
    if not result:return []
    levels=[f["rms"] for f in result]
    floor=statistics.median(levels) or 1e-6
    p90=sorted(levels)[int((len(levels)-1)*0.9)]
    for f in result:
        f["energy"]=max(0.0,min(1.0,f["rms"]/max(p90,floor*1.5)))
    return result

def build_character_performance_director(project_id: str, character_name: str, audio_url: str,
                                         fps: int=24, acting_intensity: float=0.7, performance_style: str="conversational", aligned_data: dict[str,Any] | None=None) -> dict[str,Any]:
    if not 0.25<=acting_intensity<=1.5: raise ValueError("acting_intensity must be between 0.25 and 1.5.")
    if performance_style not in {"conversational","confident","restrained","emphatic","storytelling"}: raise ValueError("Unsupported performance style.")
    audio_path=_audio_file(audio_url)
    aligned=aligned_data or transcribe_word_timestamps(audio_url)
    samples,rate=_decode_pcm(audio_path)
    features=_features(samples,rate)
    if not features: raise PerformanceDirectorError("Could not extract vocal dynamics.")
    duration=min(len(samples)/rate,120.0)
    if duration>120: features=features[:int(120/0.08)+1]
    def at(seconds: float) -> dict[str,float]:
        index=max(0,min(len(features)-1,int(seconds/0.08)))
        return features[index]
    words=aligned["words"]
    pauses=[]
    for prev,nxt in zip(words,words[1:]):
        gap=max(0.0,nxt["start"]-prev["end"])
        if gap>=0.28:
            pauses.append({"time_seconds":round(prev["end"],3),"duration_seconds":round(gap,3),"cue":"breath_or_phrase_pause","direction":"release gesture and hold eye focus"})
    peaks=[]
    for i,f in enumerate(features):
        prev=features[max(0,i-1)]["energy"]; nxt=features[min(len(features)-1,i+1)]["energy"]
        if f["energy"]>=0.82 and f["energy"]>=prev and f["energy"]>=nxt:
            peaks.append({"time_seconds":round(f["time"],3),"energy":round(f["energy"],3),"cue":"vocal_emphasis","direction":"small head accent; gesture may open"})
    keyframes=[]
    total_frames=min(int(duration*fps)+1,3601)
    for frame in range(total_frames):
        sec=frame/fps; f=at(sec); energy=f["energy"]; pitch=f["pitch_hz"]
        # Smooth, restrained performance curves; no emotion inference.
        beat=any(abs(sec-p["time_seconds"])<0.10 for p in peaks)
        phrase_release=any(abs(sec-p["time_seconds"])<0.16 for p in pauses)
        scale=acting_intensity
        style_gain={"conversational":1.0,"confident":0.9,"restrained":0.45,"emphatic":1.35,"storytelling":1.15}[performance_style]
        drive=min(1.0,energy*scale*style_gain)
        phrase_phase=math.sin(2*math.pi*sec/3.2)
        alternating=math.sin(2*math.pi*sec/2.4)
        gesture_pulse=1.0 if beat else (0.35 if energy>0.58 else 0.0)
        nod=(0.055*scale*energy) if beat else (0.0 if phrase_release else 0.012*scale*energy)
        gesture=min(1.0,energy*scale)
        keyframes.append({"frame":frame,"time_seconds":round(sec,4),
            "vocal_energy":round(energy,3),"pitch_hz":pitch,
            "delivery_level":"strong" if energy>=0.72 else ("steady" if energy>=0.3 else "quiet"),
            "channels":{"head_pitch":round(nod,4),"head_yaw":round((0.012 if beat else 0.0)*scale,4),
                "gaze_x":round(0.025 if phrase_release else 0.0,4),"gaze_y":round(-0.01*energy,4),
                "gesture_intensity":round(gesture,3), "spine_pitch":round(0.012*drive+(0.018*drive if beat else 0.0),4), "spine_sway":round(0.012*phrase_phase*drive,4), "pelvis_sway":round(0.008*alternating*drive,4), "clavicle_lift.L":round(0.025*drive*gesture_pulse,4), "clavicle_lift.R":round(0.025*drive*gesture_pulse,4), "upper_arm_swing.L":round(0.20*drive*gesture_pulse*(1.0 if beat else 0.55),4), "upper_arm_swing.R":round(-0.16*drive*gesture_pulse*(1.0 if beat else 0.55),4), "elbow_bend.L":round(0.12*drive*gesture_pulse,4), "elbow_bend.R":round(0.10*drive*gesture_pulse,4), "wrist_turn.L":round(0.06*drive*gesture_pulse,4), "wrist_turn.R":round(-0.05*drive*gesture_pulse,4), "hip_shift":round(0.012*alternating*drive,4), "knee_bend.L":round(0.008*max(0.0,alternating)*drive,4), "knee_bend.R":round(0.008*max(0.0,-alternating)*drive,4), "foot_roll.L":round(0.004*max(0.0,alternating)*drive,4), "foot_roll.R":round(0.004*max(0.0,-alternating)*drive,4)}})
    return {"format":"hifield_character_performance_director_v1","performance_id":uuid.uuid4().hex,
        "project_id":project_id,"character_name":character_name,"audio_url":audio_url,
        "duration_seconds":round(duration,3),"fps":fps,"acting_intensity":acting_intensity,"performance_style":performance_style,
        "timing_method":"audio_word_timestamps_plus_pcm_energy_and_autocorrelation_pitch",
        "transcript":aligned["text"],"aligned_words":words,"vocal_features":{
            "sample_window_seconds":0.08,"mean_rms":round(statistics.mean(f["rms"] for f in features),5),
            "peak_energy":round(max(f["energy"] for f in features),3),
            "voiced_pitch_samples":sum(1 for f in features if f["pitch_hz"]>0),
            "median_pitch_hz":round(statistics.median([f["pitch_hz"] for f in features if f["pitch_hz"]>0]),1) if any(f["pitch_hz"]>0 for f in features) else None},
        "director_beats":pauses+peaks,"keyframes":keyframes,"keyframe_count":len(keyframes),
        "limitations":["Energy and pitch are acoustic cues, not emotion recognition or acting-intent inference.",
            "Full-body curves are procedural acting suggestions, not captured biomechanics or a learned motion prior.",
            "Pitch estimates from short windows can be unreliable for noise, music, breathy or overlapping voices.",
            "The Blender importer requires a Hifield humanoid rig with pelvis, spine, clavicle, upper_arm, forearm, hand, thigh, shin and foot bones."]}
