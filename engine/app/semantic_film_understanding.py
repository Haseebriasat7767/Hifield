"""Sampled semantic film understanding using a configured vision-language model.

This is editorial decision support over representative frames, not dense video
understanding, emotion diagnosis, or automatic edit modification.
"""
from __future__ import annotations
import json, shutil, subprocess, urllib.request, urllib.error, uuid
from pathlib import Path
from .config import settings
from .semantic_consistency import _image_data_url
from .video_continuity import _video_path, _duration


def _prompt(shot: dict) -> str:
    return (
        "You are a cautious film editorial analyst. Inspect this representative frame from a generated film shot. "
        "Planned shot metadata: " + json.dumps({k: shot.get(k) for k in
        ("shot_id","scene_id","action","shot_size","camera_angle","camera_movement","dialogue_sync")}, ensure_ascii=False) +
        ". Return JSON only with: visible_subjects (array), visible_action (short string), "
        "composition (short string), lighting_and_color (short string), visual_tone (short string), "
        "possible_story_function (short string), metadata_alignment (0-100), "
        "readability (0-100), concerns (array), uncertainty (short string). "
        "Describe visible evidence only. Do not invent events outside this frame, identify real people, "
        "or claim precise emotion from facial appearance. Use low confidence when subjects are small or obscured."
    )


def analyze_shot_frame(video_url: str, shot: dict, index: int) -> dict:
    if not settings.api_key or not settings.vision_model:
        raise RuntimeError("Configure HIFIELD_API_KEY and a vision-capable HIFIELD_VISION_MODEL.")
    path = _video_path(video_url)
    duration = _duration(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise RuntimeError("FFmpeg is required for semantic film analysis.")
    timestamp = max(0.0, duration * 0.5)
    run_id = uuid.uuid4().hex
    folder = (Path(__file__).resolve().parent.parent / settings.media_dir / "semantic_frames" / run_id).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    target = folder / "representative.jpg"
    try:
        subprocess.run([ffmpeg,"-y","-hide_banner","-loglevel","error","-ss",str(timestamp),"-i",str(path),
                        "-frames:v","1","-vf","scale=1024:1024:force_original_aspect_ratio=decrease",
                        str(target)], capture_output=True, text=True, timeout=45, check=True)
    except (subprocess.TimeoutExpired, subprocess.CalledProcessError) as exc:
        raise RuntimeError(f"Could not extract representative frame for shot {shot.get('shot_id')}.") from exc
    frame_url = "/media/semantic_frames/" + run_id + "/representative.jpg"
    payload = {"model":settings.vision_model,"messages":[
        {"role":"system","content":"Analyze cinematic imagery conservatively. Return valid JSON only."},
        {"role":"user","content":[{"type":"text","text":_prompt(shot)},
          {"type":"image_url","image_url":{"url":_image_data_url(frame_url),"detail":"high"}}]}],
        "temperature":0.1,"max_tokens":650,"response_format":{"type":"json_object"}}
    req=urllib.request.Request(f"{settings.api_base}/chat/completions",data=json.dumps(payload).encode(),
        headers={"Authorization":"Bearer "+settings.api_key,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=settings.request_timeout) as response:
            raw=json.loads(response.read().decode())
        result=json.loads(raw["choices"][0]["message"]["content"])
        def score(key):
            try:return round(max(0,min(100,float(result.get(key,0)))))
            except (TypeError,ValueError):return 0
        return {"shot_id":shot.get("shot_id"),"scene_id":shot.get("scene_id"),
          "sample_timestamp_seconds":round(timestamp,3),"frame_url":frame_url,
          "visible_subjects":result.get("visible_subjects",[])[:8],
          "visible_action":str(result.get("visible_action",""))[:500],
          "composition":str(result.get("composition",""))[:500],
          "lighting_and_color":str(result.get("lighting_and_color",""))[:500],
          "visual_tone":str(result.get("visual_tone",""))[:300],
          "possible_story_function":str(result.get("possible_story_function",""))[:400],
          "metadata_alignment":score("metadata_alignment"),"readability":score("readability"),
          "concerns":result.get("concerns",[])[:8],"uncertainty":str(result.get("uncertainty",""))[:500],
          "status":"review_required" if result.get("concerns") else "screened"}
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Vision provider returned HTTP {exc.code}: {exc.read().decode(errors='replace')[:500]}") from exc
    except (urllib.error.URLError,TimeoutError,KeyError,IndexError,TypeError,ValueError,json.JSONDecodeError) as exc:
        raise RuntimeError(f"Semantic shot analysis failed: {exc}") from exc


def build_film_semantic_report(shots: list[dict], max_shots: int = 20) -> dict:
    if not shots: raise ValueError("No completed shots are available for semantic analysis.")
    if len(shots)>max_shots: raise ValueError(f"Semantic analysis is limited to {max_shots} shots per review.")
    results=[]
    for index, shot in enumerate(shots):
        try:
            results.append(analyze_shot_frame(shot["video_url"],shot,index))
        except Exception as exc:
            results.append({"shot_id":shot.get("shot_id"),"scene_id":shot.get("scene_id"),
                            "status":"error","error":str(exc)[:700]})
    successful=[x for x in results if x.get("status")!="error"]
    scene_groups={}
    for item in successful: scene_groups.setdefault(str(item.get("scene_id") or "unassigned"),[]).append(item)
    scenes=[]
    for scene_id, items in scene_groups.items():
        tones=[x["visual_tone"] for x in items if x.get("visual_tone")]
        scenes.append({"scene_id":scene_id,"shot_ids":[x.get("shot_id") for x in items],
                       "visual_tone_sequence":tones,
                       "average_metadata_alignment":round(sum(x["metadata_alignment"] for x in items)/len(items),1),
                       "average_readability":round(sum(x["readability"] for x in items)/len(items),1)})
    concerns=[{"shot_id":x.get("shot_id"),"concern":c} for x in successful for c in x.get("concerns",[])]
    return {"status":"review_required" if concerns or any(x.get("status")=="error" for x in results) else "screened",
      "shots_requested":len(shots),"shots_analyzed":len(successful),"shots_failed":len(shots)-len(successful),
      "scenes_analyzed":len(scenes),"scene_summaries":scenes,"shot_analyses":results,"film_concerns":concerns,
      "limitations":["One representative midpoint frame per shot; motion and events between frames are not observed.",
       "Visual tone and story function are model interpretations, not objective emotional truth.",
       "Vision-model scores are advisory and may be wrong; review source footage before editing.",
       "No EDL, source video, or approved cut is modified."]}
