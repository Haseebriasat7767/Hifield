"""Sample generated video frames and screen them against project visual references.

This is a low-level similarity supervisor, not semantic identity recognition.
"""
import json, re, shutil, subprocess, uuid
from pathlib import Path
from .config import settings
from .visual_consistency import _resolve_media, compare_visuals, VisualComparisonError

MEDIA_ROOT=(Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
MAX_VIDEO_BYTES=2*1024*1024*1024
MAX_VIDEO_SECONDS=900
MAX_SAMPLES=30

class VideoContinuityError(ValueError): pass

def _video_path(url):
    value=url.strip()
    if not value.startswith("/media/") or "?" in value or "#" in value:
        raise VideoContinuityError("Only local Hifield /media/ video URLs are accepted.")
    rel=value[len("/media/"):]
    if not rel or "\\" in rel or any(x in ("",".","..") for x in rel.split("/")):
        raise VideoContinuityError("Invalid video media path.")
    path=(MEDIA_ROOT/rel).resolve()
    if MEDIA_ROOT not in path.parents or not path.is_file():
        raise VideoContinuityError("Video file was not found in the local media library.")
    if path.stat().st_size>MAX_VIDEO_BYTES:
        raise VideoContinuityError("Video exceeds the 2 GB scan limit.")
    if path.suffix.lower() not in (".mp4",".mov",".m4v",".webm",".mkv"):
        raise VideoContinuityError("Unsupported video format.")
    return path

def _duration(path):
    ffprobe=shutil.which("ffprobe")
    if not ffprobe: raise VideoContinuityError("ffprobe is required. Install FFmpeg and ensure ffprobe is on PATH.")
    try:
        result=subprocess.run([ffprobe,"-v","error","-show_entries","format=duration","-of","default=noprint_wrappers=1:nokey=1",str(path)],capture_output=True,text=True,timeout=30,check=True)
        duration=float(result.stdout.strip())
    except Exception as exc:
        raise VideoContinuityError("Could not read video duration with ffprobe.") from exc
    if duration<=0 or duration>MAX_VIDEO_SECONDS:
        raise VideoContinuityError("Video duration must be between 1 second and 15 minutes.")
    return duration

def scan_video(video_url, profiles, sample_interval=2, threshold=65):
    path=_video_path(video_url)
    duration=_duration(path)
    interval=max(1,min(30,int(sample_interval)))
    threshold=max(1,min(99,int(threshold)))
    frame_count=min(MAX_SAMPLES,max(1,int(duration//interval)+1))
    ffmpeg=shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg: raise VideoContinuityError("FFmpeg is required. Install it and configure HIFIELD_FFMPEG_PATH.")
    scan_id=uuid.uuid4().hex
    frame_dir=(MEDIA_ROOT/"continuity_frames"/scan_id).resolve()
    frame_dir.mkdir(parents=True,exist_ok=True)
    pattern=str(frame_dir/"frame_%03d.jpg")
    vf=f"fps=1/{interval},scale=640:640:force_original_aspect_ratio=decrease"
    try:
        subprocess.run([ffmpeg,"-hide_banner","-loglevel","error","-i",str(path),"-vf",vf,"-frames:v",str(frame_count),"-q:v","4",pattern],capture_output=True,text=True,timeout=min(settings.render_timeout,600),check=True)
        frames=sorted(frame_dir.glob("frame_*.jpg"))
        if not frames: raise VideoContinuityError("FFmpeg did not extract any frames.")
        results=[]
        for index,frame in enumerate(frames):
            timestamp=min(index*interval,duration)
            frame_url="/media/continuity_frames/"+scan_id+"/"+frame.name
            comparisons=[]
            for profile in profiles:
                if profile.get("status")!="active": continue
                try:
                    report=compare_visuals(profile["reference_image_url"],frame_url,profile["name"])
                    comparisons.append({
                        "profile_id":profile["profile_id"],"entity_type":profile["entity_type"],
                        "entity_name":profile["name"],"similarity_score":report["similarity_score"],
                        "verdict":report["verdict"],"reference_url":profile["reference_image_url"],
                        "frame_url":frame_url
                    })
                except VisualComparisonError as exc:
                    comparisons.append({"profile_id":profile["profile_id"],"entity_type":profile["entity_type"],"entity_name":profile["name"],"error":str(exc)})
            eligible=[x for x in comparisons if "similarity_score" in x]
            flags=[x for x in eligible if x["similarity_score"]<threshold]
            results.append({
                "frame_index":index,"timestamp_seconds":round(timestamp,2),
                "timestamp_label":f"{int(timestamp//60):02d}:{int(timestamp%60):02d}",
                "frame_url":frame_url,"comparisons":comparisons,
                "flagged_entities":flags,
                "status":"review" if flags else "screened"
            })
        flagged=sum(len(x["flagged_entities"]) for x in results)
        return {
            "scan_id":scan_id,"video_url":video_url,"duration_seconds":round(duration,2),
            "sample_interval_seconds":interval,"threshold":threshold,
            "frames_sampled":len(results),"profiles_checked":len([p for p in profiles if p.get("status")=="active"]),
            "flagged_comparisons":flagged,
            "overall_status":"review_required" if flagged else "no_low_similarity_flags",
            "summary":("Potential visual differences found. Review flagged frames manually." if flagged else "No low-similarity flags were found in sampled frames; this does not prove identity continuity."),
            "frames":results,
            "limitations":[
                "Only sampled frames are checked; changes between sampled frames may be missed.",
                "The comparison uses low-level perceptual hash and colour distribution, not semantic face or object recognition.",
                "Wide shots, close-ups, different poses, lighting and camera angles can create false flags or false reassurance.",
                "A frame that resembles a reference does not prove the named entity is present.",
                "Human review is required before approving continuity."
            ]
        }
    except subprocess.TimeoutExpired as exc:
        raise VideoContinuityError("Video frame extraction timed out.") from exc
    except subprocess.CalledProcessError as exc:
        detail=(exc.stderr or "FFmpeg failed")[-1000:]
        raise VideoContinuityError("FFmpeg could not extract frames: "+detail) from exc
