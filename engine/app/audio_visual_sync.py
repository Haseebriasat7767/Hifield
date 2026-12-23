"""Film-wide audio/visual synchronization diagnostics and repair recommendations."""
from __future__ import annotations
from typing import Any
import math

_FORMAT = "hifield_audio_visual_sync_v1"

def _number(value: Any, name: str, default: float = 0.0) -> float:
    try: result = float(value if value is not None else default)
    except (TypeError, ValueError): raise ValueError(f"{name} must be numeric.")
    if not math.isfinite(result): raise ValueError(f"{name} must be finite.")
    return result

def build_audio_visual_sync_report(plan_id: str, jobs: list[dict[str, Any]], audio_assets: list[dict[str, Any]], acting_tracks: list[dict[str, Any]], tolerance_seconds: float = 0.12) -> dict:
    tolerance = _number(tolerance_seconds, "tolerance_seconds")
    if not 0.02 <= tolerance <= 1.0: raise ValueError("Sync tolerance must be between 0.02 and 1 second.")
    if len(jobs)>80 or len(audio_assets)>160 or len(acting_tracks)>160: raise ValueError("Sync review exceeds supported plan limits.")
    expected, completed, sequence = {}, {}, []
    for row in jobs:
        payload=row.get("payload") or {}
        if payload.get("plan_id")!=plan_id: continue
        shot=payload.get("shot") or {}; sid=str(shot.get("shot_id") or "")
        if not sid: continue
        expected[sid]=shot; result=row.get("result") or {}
        if row.get("status")=="succeeded" and result.get("video_url"): completed[sid]=result
        if not sequence and payload.get("assembly_sequence"): sequence=payload["assembly_sequence"]
    if not expected: raise ValueError("No production shots were found for this plan.")
    order=[str(x.get("shot_id")) for x in sequence if isinstance(x,dict) and str(x.get("shot_id")) in expected]
    order += [sid for sid in expected if sid not in order]
    shots=[]; cursor=0.0
    for sid in order:
        shot=expected[sid]; result=completed.get(sid) or {}
        duration=max(.1,min(_number(result.get("duration_seconds") or shot.get("duration_seconds"),f"{sid} duration",5),1800))
        shots.append({"shot_id":sid,"scene_id":str(shot.get("scene_id") or ""),"start_seconds":round(cursor,3),"end_seconds":round(cursor+duration,3),"duration_seconds":round(duration,3),"status":"complete" if sid in completed else "incomplete"})
        cursor+=duration
    acting_by_asset={str(t.get("dialogue_asset_id")):t for t in acting_tracks if t.get("dialogue_asset_id")}
    issues=[]; items=[]; intervals={}
    for index,asset in enumerate(audio_assets):
        kind=str(asset.get("kind") or "dialogue")
        if kind not in {"dialogue","dialogue_candidate","dialogue_backup","music","sfx","ambience"} or kind in {"dialogue_candidate","dialogue_backup"}: continue
        aid=str(asset.get("id") or f"{kind}-{index+1}")
        start=max(0,_number(asset.get("start",asset.get("timeline_start_seconds")),f"{aid} start")); duration=max(.05,min(_number(asset.get("duration",asset.get("duration_seconds")),f"{aid} duration",cursor),3600)); end=start+duration
        character=str(asset.get("character") or "")
        overlaps=[s for s in shots if start<s["end_seconds"] and end>s["start_seconds"]]
        covered=sum(max(0,min(end,s["end_seconds"])-max(start,s["start_seconds"])) for s in overlaps); coverage=min(1,covered/duration)
        entry={"asset_id":aid,"kind":kind,"label":str(asset.get("label") or kind),"character":character,"start_seconds":round(start,3),"end_seconds":round(end,3),"duration_seconds":round(duration,3),"picture_coverage":round(coverage,3),"overlapping_shots":[s["shot_id"] for s in overlaps]}
        if kind=="dialogue":
            if character.strip(): intervals.setdefault(character.casefold(),[]).append((start,end,aid))
            track=acting_by_asset.get(aid)
            if track:
                acting_duration=_number(track.get("duration_seconds"),f"{aid} acting duration",duration); drift=acting_duration-duration
                words = track.get("aligned_words") or []
                phoneme_data = track.get("phoneme_timeline") or {}
                phones = phoneme_data.get("phonemes") or []
                last_word_end = max((_number(word.get("end"), "word end") for word in words if isinstance(word, dict)), default=0.0)
                last_phone_end = max((_number(phone.get("end"), "phoneme end") for phone in phones if isinstance(phone, dict)), default=0.0)
                entry["acting_track"]={"acting_id":track.get("acting_id"),"duration_seconds":round(acting_duration,3),"duration_drift_seconds":round(drift,3),"keyframe_count":int(track.get("keyframe_count") or 0),"word_count":len(words),"last_word_end_seconds":round(last_word_end,3),"phoneme_count":int(phoneme_data.get("phoneme_count") or len(phones)),"last_phoneme_end_seconds":round(last_phone_end,3),"fps":track.get("fps")}
                if last_word_end > duration + tolerance or last_phone_end > duration + tolerance:
                    issues.append({"severity":"warning","code":"speech_timing_exceeds_audio","asset_id":aid,"title":"Speech timing extends beyond dialogue audio","detail":f"Last word/phoneme ends at {max(last_word_end,last_phone_end):.3f}s but audio duration is {duration:.3f}s.","recommendation":"Rebuild word and phoneme timing from the current dialogue take before export."})
                if abs(drift)>tolerance: issues.append({"severity":"warning","code":"acting_duration_drift","asset_id":aid,"title":"Acting track duration differs from dialogue","detail":f"Acting is {drift:+.3f}s relative to the audio take.","recommendation":"Regenerate or retime the acting track against the currently active dialogue asset."})
            else:
                entry["acting_track"]=None; issues.append({"severity":"warning","code":"missing_acting_track","asset_id":aid,"title":"Dialogue has no unified acting track","detail":"No saved facial/body acting track is linked to this active dialogue asset.","recommendation":"Generate an audio-driven acting track and review lip articulation before export."})
            if coverage<.98: issues.append({"severity":"warning","code":"dialogue_outside_picture","asset_id":aid,"title":"Dialogue extends beyond available picture","detail":f"Only {coverage:.0%} of this dialogue take overlaps the assembled shot sequence.","recommendation":"Move, trim or extend picture/audio after checking intended off-screen dialogue."})
        elif coverage<.98: issues.append({"severity":"info","code":"sound_asset_outside_picture","asset_id":aid,"title":"Sound asset extends beyond picture","detail":f"Only {coverage:.0%} of this sound asset overlaps the assembled film.","recommendation":"Trim or reposition the cue, or confirm its tail is intentionally outside picture."})
        items.append(entry)
    for character,spans in intervals.items():
        spans.sort()
        for previous,current in zip(spans,spans[1:]):
            if current[0]<previous[1]-tolerance: issues.append({"severity":"warning","code":"same_character_dialogue_overlap","asset_id":current[2],"related_asset_id":previous[2],"title":"Overlapping dialogue for the same character","detail":f"Character key '{character}' has simultaneous active dialogue takes.","recommendation":"Check whether overlap is intentional; otherwise retime or mute the duplicate take."})
    for shot in shots:
        if shot["status"]!="complete": issues.append({"severity":"warning","code":"incomplete_picture","shot_id":shot["shot_id"],"title":"Shot footage is not complete","detail":"Final synchronization cannot be verified for this planned shot.","recommendation":"Complete shot generation before final synchronization approval."})
    counts={name:sum(1 for x in issues if x["severity"]==name) for name in ("critical","warning","info")}
    return {"format":_FORMAT,"plan_id":plan_id,"status":"needs_review" if issues else "no_detected_timing_issues","tolerance_seconds":tolerance,"duration_seconds":round(cursor,3),"shot_timeline":shots,"audio_timeline":items,"issues":issues,"summary":{"shots":len(shots),"completed_shots":sum(s["status"]=="complete" for s in shots),"audio_assets":len(items),"dialogue_assets":sum(x["kind"]=="dialogue" for x in items),"acting_tracks":sum(x["kind"]=="dialogue" and x["acting_track"] is not None for x in items),"issue_counts":counts},"limitations":["Review compares saved timeline metadata and acting-track durations; it does not listen to final mix or measure lip motion in rendered frames.","Dialogue overlaps may be intentional; review original audio.","Picture coverage is based on sequential shot durations and does not prove semantic speaker visibility.","Report is advisory and read-only; it never changes audio, acting tracks, footage or EDL."]}
