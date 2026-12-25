"""Sample generated video frames and screen them against project visual references.

This is a low-level similarity supervisor, not semantic identity recognition.
"""
import json, re, shutil, subprocess, uuid, tempfile, urllib.request
from urllib.parse import urlsplit
from pathlib import Path
from .config import settings
from .visual_consistency import _resolve_media, compare_visuals, VisualComparisonError
from .semantic_consistency import compare_semantic_identity, SemanticEvaluationError

MEDIA_ROOT=(Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
MAX_VIDEO_BYTES=2*1024*1024*1024
MAX_VIDEO_SECONDS=900
MAX_SAMPLES=30

class VideoContinuityError(ValueError): pass

def _video_path(url):
    value = str(url or "").strip()
    if value.startswith("/media/"):
        rel = value[len("/media/"):]
        if not rel or "\\" in rel or any(x in ("", ".", "..") for x in rel.split("/")):
            raise VideoContinuityError("Invalid video media path.")
        path = (MEDIA_ROOT / rel).resolve()
        if MEDIA_ROOT not in path.parents or not path.is_file():
            raise VideoContinuityError("Video file was not found in the local media library.")
    else:
        # Cross-worker repair may receive a short-lived private Supabase signed URL.
        # Only the configured project storage host and configured private bucket are allowed.
        parsed = urlsplit(value)
        configured = urlsplit(settings.supabase_url)
        expected_hosts = {(configured.hostname or ""), (configured.hostname or "").replace(".supabase.co", ".storage.supabase.co")}
        prefix = f"/storage/v1/object/sign/{settings.supabase_storage_bucket}/"
        if (parsed.scheme != "https" or not parsed.hostname or parsed.hostname not in expected_hosts
                or parsed.username or parsed.password or not parsed.path.startswith(prefix)
                or not parsed.query or parsed.fragment):
            raise VideoContinuityError("Only local media or signed URLs from the configured private Supabase bucket are accepted.")
        suffix = Path(parsed.path).suffix.lower()
        if suffix not in (".mp4", ".mov", ".m4v", ".webm", ".mkv"):
            suffix = ".mp4"
        target = Path(tempfile.gettempdir()) / f"hifield-private-source-{uuid.uuid4().hex}{suffix}"
        total = 0
        try:
            with urllib.request.urlopen(urllib.request.Request(value, headers={"Accept": "application/octet-stream"}), timeout=120) as response, target.open("wb") as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > MAX_VIDEO_BYTES:
                        raise VideoContinuityError("Video exceeds the 2 GB scan limit.")
                    output.write(chunk)
        except VideoContinuityError:
            target.unlink(missing_ok=True)
            raise
        except Exception as exc:
            target.unlink(missing_ok=True)
            raise VideoContinuityError("Could not retrieve the private shared video object.") from exc
        if total == 0:
            target.unlink(missing_ok=True)
            raise VideoContinuityError("Private shared video object was empty.")
        path = target
    if path.stat().st_size > MAX_VIDEO_BYTES:
        raise VideoContinuityError("Video exceeds the 2 GB scan limit.")
    if path.suffix.lower() not in (".mp4", ".mov", ".m4v", ".webm", ".mkv"):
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
    path = _video_path(video_url)
    duration = _duration(path)
    interval = max(1, min(30, int(sample_interval)))
    threshold = max(1, min(99, int(threshold)))
    frame_count = min(MAX_SAMPLES, max(1, int(duration // interval) + 1))
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoContinuityError("FFmpeg is required. Install it and configure HIFIELD_FFMPEG_PATH.")
    scan_id = uuid.uuid4().hex
    frame_dir = (MEDIA_ROOT / "continuity_frames" / scan_id).resolve()
    frame_dir.mkdir(parents=True, exist_ok=True)
    pattern = str(frame_dir / "frame_%03d.jpg")
    vf = f"fps=1/{interval},scale=640:640:force_original_aspect_ratio=decrease"
    try:
        subprocess.run(
            [ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
             "-vf", vf, "-frames:v", str(frame_count), "-q:v", "4", pattern],
            capture_output=True, text=True, timeout=min(settings.render_timeout, 600), check=True,
        )
        frames = sorted(frame_dir.glob("frame_*.jpg"))
        if not frames:
            raise VideoContinuityError("FFmpeg did not extract any frames.")
        results = []
        semantic_budget = 12
        semantic_used = 0
        for index, frame in enumerate(frames):
            timestamp = min(index * interval, duration)
            frame_url = "/media/continuity_frames/" + scan_id + "/" + frame.name
            comparisons = []
            for profile in profiles:
                if profile.get("status") != "active":
                    continue
                try:
                    report = compare_visuals(profile["reference_image_url"], frame_url, profile["name"])
                    comparison = {
                        "profile_id": profile["profile_id"],
                        "entity_type": profile["entity_type"],
                        "entity_name": profile["name"],
                        "similarity_score": report["similarity_score"],
                        "perceptual_verdict": report["verdict"],
                        "verdict": report["verdict"],
                        "reference_url": profile["reference_image_url"],
                        "frame_url": frame_url,
                    }
                    if semantic_used < semantic_budget:
                        semantic_used += 1
                        try:
                            semantic = compare_semantic_identity(
                                profile["reference_image_url"], frame_url, profile["name"],
                                profile.get("description", ""), profile.get("visual_attributes", {}),
                            )
                            comparison["semantic"] = semantic
                            comparison["verdict"] = semantic["verdict"]
                        except SemanticEvaluationError as semantic_exc:
                            comparison["semantic_error"] = str(semantic_exc)
                    comparisons.append(comparison)
                except VisualComparisonError as exc:
                    comparisons.append({
                        "profile_id": profile["profile_id"],
                        "entity_type": profile["entity_type"],
                        "entity_name": profile["name"],
                        "error": str(exc),
                    })
            eligible = [item for item in comparisons if "similarity_score" in item]
            flags = [
                item for item in eligible
                if (
                    item.get("semantic", {}).get("identity_match") is False
                    and item.get("semantic", {}).get("confidence", 0) >= 70
                ) or (
                    "semantic" not in item and item["similarity_score"] < threshold
                )
            ]
            results.append({
                "frame_index": index,
                "timestamp_seconds": round(timestamp, 2),
                "timestamp_label": f"{int(timestamp // 60):02d}:{int(timestamp % 60):02d}",
                "frame_url": frame_url,
                "comparisons": comparisons,
                "flagged_entities": flags,
                "status": "review" if flags else "screened",
            })
        flagged = sum(len(item["flagged_entities"]) for item in results)
        return {
            "scan_id": scan_id,
            "video_url": video_url,
            "duration_seconds": round(duration, 2),
            "sample_interval_seconds": interval,
            "threshold": threshold,
            "frames_sampled": len(results),
            "profiles_checked": len([profile for profile in profiles if profile.get("status") == "active"]),
            "semantic_checks_completed": semantic_used,
            "semantic_check_limit": semantic_budget,
            "flagged_comparisons": flagged,
            "overall_status": "review_required" if flagged else "no_low_similarity_flags",
            "summary": (
                "Potential visual differences found. Review flagged frames manually."
                if flagged else
                "No low-similarity flags were found in sampled frames; this does not prove identity continuity."
            ),
            "frames": results,
            "limitations": [
                "Only sampled frames are checked; changes between sampled frames may be missed.",
                "Up to 12 frame/profile pairs receive vision-model semantic checks; remaining pairs use perceptual hash and colour screening.",
                "Wide shots, close-ups, different poses, lighting and camera angles can create false flags or false reassurance.",
                "A frame that resembles a reference does not prove the named entity is present.",
                "Human review is required before approving continuity.",
            ],
        }
    except subprocess.TimeoutExpired as exc:
        raise VideoContinuityError("Video frame extraction timed out.") from exc
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or "FFmpeg failed")[-1000:]
        raise VideoContinuityError("FFmpeg could not extract frames: " + detail) from exc

def prepare_repair_references(video_url, timestamp, profile_id, profile_reference_url, public_base_url, neighbor_video_urls=None):
    """Extract a short editable source segment plus boundary stills for Kling Omni."""
    source = _video_path(video_url)
    duration = _duration(source)
    if duration < 3.0:
        raise VideoContinuityError("Kling Omni base-video editing requires at least 3 seconds of source footage.")
    clip_duration = min(8.0, duration)
    start = max(0.0, min(float(timestamp) - clip_duration / 2, duration - clip_duration))
    end = start + clip_duration
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoContinuityError("FFmpeg is required to prepare model-specific repair references.")
    repair_id = uuid.uuid4().hex
    root = (MEDIA_ROOT / "repair_inputs" / repair_id).resolve()
    root.mkdir(parents=True, exist_ok=False)
    video_path = root / "source_segment.mp4"
    try:
        subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{start:.3f}", "-i", str(source), "-t", f"{clip_duration:.3f}", "-map", "0:v:0", "-map", "0:a?", "-vf", "scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24", "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(video_path)], capture_output=True, text=True, timeout=180, check=True)
        still_urls = []
        neighbors = neighbor_video_urls or {}
        neighbor_slots = []
        if isinstance(neighbors, dict) and (neighbors.get("previous") or neighbors.get("next")):
            for index, role in enumerate(("previous", "next")):
                neighbor_url = neighbors.get(role)
                if not neighbor_url:
                    neighbor_slots.append(None)
                    continue
                neighbor_path = _video_path(neighbor_url)
                neighbor_duration = _duration(neighbor_path)
                point = max(0.0, neighbor_duration - 0.15) if role == "previous" else 0.0
                still = root / f"neighbor_{index + 1}.jpg"
                subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{point:.3f}", "-i", str(neighbor_path), "-frames:v", "1", "-vf", "scale=1024:1024:force_original_aspect_ratio=decrease", str(still)], capture_output=True, text=True, timeout=45, check=True)
                still_urls.append("/media/repair_inputs/" + repair_id + "/" + still.name)
                neighbor_slots.append("/media/repair_inputs/" + repair_id + "/" + still.name)
            # Keep fixed opening/closing slots so a missing previous shot is not mistaken for the next shot.
        else:
            points = [max(0.0, start - 0.5), min(max(0.0, duration - 0.1), end + 0.5)]
            for index, point in enumerate(points):
                still = root / f"neighbor_{index + 1}.jpg"
                subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{point:.3f}", "-i", str(source), "-frames:v", "1", "-vf", "scale=1024:1024:force_original_aspect_ratio=decrease", str(still)], capture_output=True, text=True, timeout=45, check=True)
                still_urls.append("/media/repair_inputs/" + repair_id + "/" + still.name)
        video_ref = "/media/repair_inputs/" + repair_id + "/" + video_path.name
        # The flagged scan frame is a useful additional reference, but the edited source
        # segment itself is the motion/base input.
        return {
            "reference_video_url": public_base_url + video_ref,
            "reference_image_urls": [public_base_url + profile_reference_url, *[public_base_url + u for u in still_urls]],
            "source_segment_url": video_ref,
            "neighbor_frame_urls": neighbor_slots if neighbor_slots else still_urls,
            "segment_start_seconds": round(start, 3),
            "segment_duration_seconds": round(clip_duration, 3),
        }
    except subprocess.TimeoutExpired as exc:
        raise VideoContinuityError("Preparing repair reference footage timed out.") from exc
    except subprocess.CalledProcessError as exc:
        raise VideoContinuityError("Could not extract the source segment and neighboring reference frames.") from exc



def merge_replacement_segment(source_video_url, replacement_video_url, segment_start_seconds, segment_duration_seconds=None):
    """Patch a generated segment into its original shot while preserving original duration/audio."""
    source = _video_path(source_video_url)
    replacement = _video_path(replacement_video_url)
    start = max(0.0, float(segment_start_seconds))
    segment_duration = max(0.1, float(segment_duration_seconds or 8.0))
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise VideoContinuityError("FFmpeg and ffprobe are required to merge replacement footage.")
    try:
        probe = subprocess.run(
            [ffprobe, "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height,r_frame_rate", "-of", "json", str(source)],
            capture_output=True, text=True, timeout=30, check=True,
        )
        stream = json.loads(probe.stdout)["streams"][0]
        width, height = int(stream["width"]), int(stream["height"])
        fps = str(stream.get("avg_frame_rate") or stream.get("r_frame_rate") or "24/1")
        if fps == "0/0":
            fps = "24/1"
        merge_id = uuid.uuid4().hex
        folder = (MEDIA_ROOT / "repair_merged").resolve()
        folder.mkdir(parents=True, exist_ok=True)
        output = folder / f"{merge_id}.mp4"
        filter_complex = (
            f"[1:v]scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,fps={fps},setsar=1,"
            f"trim=duration={segment_duration:.6f},setpts=PTS-STARTPTS+{start:.6f}/TB[repair];"
            "[0:v][repair]overlay=eof_action=pass:shortest=0[outv]"
        )
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-i", str(source),
             "-i", str(replacement), "-filter_complex", filter_complex,
             "-map", "[outv]", "-map", "0:a?", "-c:v", "libx264", "-preset", "veryfast",
             "-crf", "20", "-c:a", "copy", "-movflags", "+faststart", str(output)],
            capture_output=True, text=True, timeout=300, check=True,
        )
        return "/media/repair_merged/" + output.name
    except subprocess.TimeoutExpired as exc:
        raise VideoContinuityError("Merging the replacement segment into the original shot timed out.") from exc
    except (subprocess.CalledProcessError, KeyError, IndexError, ValueError) as exc:
        raise VideoContinuityError("Could not merge the replacement segment with the original shot.") from exc


def evaluate_replacement_video(video_url, profiles, neighbor_reference_urls=None, threshold=65, focus_timestamp=None):
    """Screen replacement frames against canonical identities and original neighboring context."""
    path = _video_path(video_url)
    duration = _duration(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise VideoContinuityError("FFmpeg is required to evaluate replacement footage.")
    scan_id = uuid.uuid4().hex
    folder = (MEDIA_ROOT / "continuity_frames" / ("repair_" + scan_id)).resolve()
    folder.mkdir(parents=True, exist_ok=False)
    samples = [0.25, duration / 2, max(0.0, duration - 0.25)]
    if focus_timestamp is not None:
        focus = max(0.0, min(duration - 0.05, float(focus_timestamp)))
        samples.extend([max(0.0, focus - 1.0), focus, min(duration - 0.05, focus + 1.0)])
    samples = sorted(set(round(point, 3) for point in samples))
    frames = []
    for i, point in enumerate(samples):
        target = folder / f"frame_{i:02d}.jpg"
        try:
            subprocess.run([ffmpeg, "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{point:.3f}", "-i", str(path), "-frames:v", "1", "-vf", "scale=640:640:force_original_aspect_ratio=decrease", str(target)], capture_output=True, text=True, timeout=45, check=True)
        except Exception as exc:
            raise VideoContinuityError("Could not extract replacement evaluation frames.") from exc
        frames.append((point, "/media/continuity_frames/repair_" + scan_id + "/" + target.name))
    identity_results = []
    for point, frame_url in frames:
        for profile in profiles:
            if profile.get("status") != "active":
                continue
            item = {"timestamp_seconds": round(point, 2), "profile_id": profile["profile_id"], "entity_name": profile["name"]}
            try:
                report = compare_visuals(profile["reference_image_url"], frame_url, profile["name"])
                item.update({"similarity_score": report["similarity_score"], "perceptual_verdict": report["verdict"]})
            except VisualComparisonError as exc:
                item["perceptual_error"] = str(exc)
            try:
                semantic = compare_semantic_identity(
                    profile["reference_image_url"], frame_url, profile["name"],
                    profile.get("description", ""), profile.get("visual_attributes", {})
                )
                item["semantic"] = semantic
                item["verdict"] = semantic["verdict"]
            except SemanticEvaluationError as exc:
                item["semantic_error"] = str(exc)
                item["verdict"] = item.get("perceptual_verdict", "uncertain")
            identity_results.append(item)
    boundary_results = []
    refs = neighbor_reference_urls or []
    if refs:
        for idx, (point, frame_url) in enumerate((frames[0], frames[-1])):
            ref_url = refs[idx] if idx < len(refs) else None
            if not ref_url:
                continue
            try:
                report = compare_visuals(ref_url, frame_url, "Neighboring footage boundary")
                boundary_results.append({"boundary": "opening" if idx == 0 else "closing", "similarity_score": report["similarity_score"], "verdict": report["verdict"], "reference_url": ref_url, "candidate_url": frame_url})
            except VisualComparisonError as exc:
                boundary_results.append({"boundary": "opening" if idx == 0 else "closing", "error": str(exc)})
    scores = [x["similarity_score"] for x in identity_results if "similarity_score" in x]
    semantic_checks = [x for x in identity_results if "semantic" in x]
    flagged = [x for x in identity_results if (x.get("semantic", {}).get("identity_match") is False and x.get("semantic", {}).get("confidence", 0) >= 70) or ("semantic" not in x and x.get("similarity_score", 100) < threshold)]
    boundary_flags = [x for x in boundary_results if x.get("similarity_score", 100) < threshold]
    return {
        "evaluation_id": scan_id, "replacement_video_url": video_url, "frames_sampled": len(frames),
        "identity_checks": identity_results, "semantic_checks_completed": len(semantic_checks), "semantic_checks_failed": sum(1 for x in identity_results if "semantic_error" in x), "neighbor_boundary_checks": boundary_results,
        "average_identity_similarity": round(sum(scores)/len(scores), 1) if scores else None,
        "flagged_identity_checks": len(flagged),
        "flagged_neighbor_boundaries": len(boundary_flags),
        "status": "review_required" if flagged or boundary_flags or not scores else "screened",
        "limitations": ["Vision-model semantic matching is probabilistic and is not biometric face recognition or proof of identity.", "If the vision provider is unavailable, the evaluator falls back to perceptual screening for that comparison.", "Neighbor boundary similarity remains low-level and is not motion-aware temporal analysis.", "Human approval remains required."]
    }
