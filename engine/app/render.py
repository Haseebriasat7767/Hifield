"""Local FFmpeg renderer backed by Hifield's selectable durable render queue.

Queue state can live in SQLite or Supabase/PostgreSQL. FFmpeg inputs and outputs
remain on local disk, so this renderer is still a single-host execution design.
"""
import logging
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path
from .render_queue import initialize_queue, create_job, get_job, get_worker_job, update_job, claim_next_job, retry_job, renew_job_lease
from urllib.parse import urlsplit

from .config import settings
from .media_storage import use_remote_media, upload_render_output

class RenderError(RuntimeError):
    pass

BASE = Path(__file__).resolve().parent.parent
MEDIA_ROOT = (BASE / settings.media_dir).resolve()
JOBS_ROOT = MEDIA_ROOT / "renders"
JOBS_ROOT.mkdir(parents=True, exist_ok=True)
_MAX_CLIPS = 80
_MAX_DURATION = 60 * 60
_MAX_FILE_BYTES = 2 * 1024 * 1024 * 1024


def _safe_source(value: str, owner_id=None, staging_dir=None, input_name="input") -> Path:
    if not isinstance(value, str) or not value:
        raise RenderError("Every clip needs a local Hifield media URL.")
    parsed = urlsplit(value)
    path = parsed.path if parsed.scheme else value
    if parsed.scheme and parsed.scheme not in ("http", "https"):
        raise RenderError("Unsupported media URL scheme.")
    if not path.startswith("/media/"):
        raise RenderError("Only local /media/ assets can be rendered.")
    relative = path[len("/media/"):]
    candidate = (MEDIA_ROOT / relative).resolve()
    if MEDIA_ROOT not in candidate.parents or not candidate.is_file():
        raise RenderError("A referenced media asset is missing or outside the media library.")
    if candidate.stat().st_size > _MAX_FILE_BYTES:
        raise RenderError("A source media file exceeds the 2 GB render limit.")
    return candidate


def _resolve_source(value, owner_id, staging_dir, input_name):
    if isinstance(value, str) and (value.startswith("supabase-object://") or value.startswith("https://")):
        if not owner_id:
            raise RenderError("Private media inputs require an authenticated render owner.")
        try:
            if value.startswith("supabase-object://"):
                from .media_storage import download_render_input
                candidate = download_render_input(value, owner_id, staging_dir / (input_name + ".bin"))
            else:
                from .supabase_storage import download_signed_object_url_to_file
                candidate = download_signed_object_url_to_file(
                    value, owner_id, staging_dir / (input_name + ".bin"), _MAX_FILE_BYTES
                )
        except Exception as exc:
            raise RenderError("A private render input could not be securely downloaded.") from exc
        if candidate.stat().st_size > _MAX_FILE_BYTES:
            raise RenderError("A source media file exceeds the 2 GB render limit.")
        return candidate
    return _safe_source(value)


def _write_job(job: dict) -> None:
    update_job(job)


def _read_job(job_id: str) -> dict:
    return get_worker_job(job_id)


def build_video_grade_filter(clip: dict) -> str:
    """Return a bounded FFmpeg color-correction chain for one shot."""
    brightness = max(-0.2, min(0.2, float(clip.get("color_brightness", 0))))
    contrast = max(0.5, min(2.0, float(clip.get("color_contrast", 1))))
    saturation = max(0.0, min(2.0, float(clip.get("color_saturation", 1))))
    gamma = max(0.5, min(2.0, float(clip.get("color_gamma", 1))))
    sharpen = max(0.0, min(1.0, float(clip.get("sharpen", 0))))
    chain = f"eq=brightness={brightness:.3f}:contrast={contrast:.3f}:saturation={saturation:.3f}:gamma={gamma:.3f}"
    if sharpen > 0:
        amount = sharpen * 1.5
        chain += f",unsharp=5:5:{amount:.3f}:5:5:0"
    return chain


def _srt_time(seconds: float) -> str:
    millis = max(0, int(seconds * 1000))
    hours, rem = divmod(millis, 3600000)
    minutes, rem = divmod(rem, 60000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02}:{minutes:02}:{secs:02},{ms:03}"


def _run_render(job_id: str, edl: dict, title: str, width: int, height: int, fps: int) -> None:
    job = _read_job(job_id)
    work = JOBS_ROOT / job_id
    work.mkdir(parents=True, exist_ok=True)
    output = JOBS_ROOT / f"{job_id}.mp4"
    try:
        ffmpeg = settings.ffmpeg_path
        if not shutil.which(ffmpeg) and not Path(ffmpeg).is_file():
            raise RenderError(f"FFmpeg executable '{ffmpeg}' was not found. Install FFmpeg and set HIFIELD_FFMPEG_PATH if needed.")
        clips = sorted(edl["clips"], key=lambda c: (float(c.get("start", 0)), int(c.get("order", 0))))
        video_clips = [c for c in clips if c.get("track", "V1") == "V1" and c.get("kind") in ("video", "image")]
        audio_clips = [c for c in clips if c.get("track", "V1") == "A1" and c.get("kind") == "voice"]
        if not video_clips:
            raise RenderError("Add at least one video or image clip to the V1 track before rendering.")
        inputs = []
        video_meta = []
        cursor = 0.0
        previous_transition = None
        for clip in video_clips:
            source = _resolve_source(clip.get("url", ""), job.get("owner_id"), work, "source-" + str(len(inputs)))
            trim_in = max(0.0, float(clip.get("trimIn", 0)))
            duration = max(0.1, float(clip.get("duration", 5)) - trim_in - max(0.0, float(clip.get("trimOut", 0))))
            duration = min(duration, 1800)
            index = len(inputs)
            inputs.extend(["-loop", "1", "-t", str(duration), "-i", str(source)] if clip.get("kind") == "image" else ["-ss", str(trim_in), "-t", str(duration), "-i", str(source)])
            transition = clip.get("transition", "cut")
            overlap = min(0.5, duration, cursor) if video_meta and transition in ("cross-dissolve", "fade-through-black", "dip-to-white") else 0.0
            start = max(0.0, cursor - overlap)
            video_meta.append({"index": index, "duration": duration, "start": start, "subtitle": str(clip.get("subtitle", "")).strip(), "transition": transition, "overlap": overlap, "grade": build_video_grade_filter(clip)})
            cursor = start + duration
        if cursor > _MAX_DURATION:
            raise RenderError("The assembled picture duration exceeds the one-hour render limit.")
        for n, clip in enumerate(audio_clips):
            source = _resolve_source(clip.get("url", ""), job.get("owner_id"), work, "audio-" + str(n))
            inputs.extend(["-i", str(source)])
        args = [ffmpeg, "-y", "-hide_banner", "-loglevel", "error"]
        args.extend(inputs)
        filters = []
        vlabels = []
        for n, meta in enumerate(video_meta):
            label = f"v{n}"
            filters.append(f"[{meta['index']}:v]trim=duration={meta['duration']:.3f},setpts=PTS-STARTPTS,{meta['grade']},scale={width}:{height}:force_original_aspect_ratio=decrease,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p,settb=AVTB[{label}]")
            vlabels.append(f"[{label}]")
        if len(vlabels) == 1:
            filters.append(f"{vlabels[0]}null[vout]")
        else:
            previous = vlabels[0]
            elapsed = video_meta[0]["duration"]
            for n in range(1, len(vlabels)):
                meta = video_meta[n]
                transition = meta["transition"]
                overlap = meta["overlap"]
                if overlap:
                    effect = "fade" if transition == "cross-dissolve" else "fadeblack" if transition == "fade-through-black" else "fadewhite"
                    elapsed -= overlap
                    next_label = f"vx{n}"
                    filters.append(f"{previous}{vlabels[n]}xfade=transition={effect}:duration={overlap:.3f}:offset={elapsed:.3f}[{next_label}]")
                    previous = f"[{next_label}]"
                else:
                    next_label = f"vx{n}"
                    filters.append(f"{previous}{vlabels[n]}concat=n=2:v=1:a=0[{next_label}]")
                    previous = f"[{next_label}]"
                elapsed += meta["duration"]
            filters.append(f"{previous}null[vout]")
        audio_labels = []
        dialogue_labels = []
        duckable_labels = []
        foreground_labels = []
        for n, clip in enumerate(audio_clips):
            input_index = len(video_meta) + n
            trim_in = max(0.0, float(clip.get("trimIn", 0)))
            duration = max(0.1, float(clip.get("duration", 5)) - trim_in - max(0.0, float(clip.get("trimOut", 0))))
            start = max(0.0, float(clip.get("start", 0)))
            delay = int(start * 1000)
            volume = max(0.0, min(1.5, float(clip.get("volume", 100)) / 100))
            label = f"a{n}"
            fade_in = max(0.0, min(float(clip.get("fadeIn", 0)), duration))
            fade_out = max(0.0, min(float(clip.get("fadeOut", 0)), duration))
            audio_filter = f"[{input_index}:a]atrim=start={trim_in:.3f}:duration={duration:.3f},asetpts=PTS-STARTPTS,volume={volume:.3f}"
            if fade_in:
                audio_filter += f",afade=t=in:st=0:d={fade_in:.3f}"
            if fade_out:
                audio_filter += f",afade=t=out:st={max(0.0,duration-fade_out):.3f}:d={fade_out:.3f}"
            audio_filter += f",adelay={delay}|{delay}[{label}]"
            filters.append(audio_filter)
            audio_labels.append(f"[{label}]")
            role = str(clip.get("audio_role") or "dialogue").lower()
            if role == "dialogue":
                dialogue_labels.append(f"[{label}]")
            elif bool(clip.get("dialogue_ducking", False)):
                duckable_labels.append(f"[{label}]")
            else:
                foreground_labels.append(f"[{label}]")
        if audio_labels:
            mix_inputs = []
            if dialogue_labels:
                filters.append("".join(dialogue_labels) + f"amix=inputs={len(dialogue_labels)}:duration=longest:dropout_transition=2[dialoguemix]")
                mix_inputs.append("[dialoguemix]")
            if duckable_labels:
                filters.append("".join(duckable_labels) + f"amix=inputs={len(duckable_labels)}:duration=longest:dropout_transition=2[bedmix]")
                if dialogue_labels:
                    filters.append("[bedmix][dialoguemix]sidechaincompress=threshold=0.025:ratio=8:attack=20:release=420:makeup=1[duckedbed]")
                    mix_inputs.append("[duckedbed]")
                else:
                    mix_inputs.append("[bedmix]")
            if foreground_labels:
                filters.append("".join(foreground_labels) + f"amix=inputs={len(foreground_labels)}:duration=longest:dropout_transition=2[foregroundmix]")
                mix_inputs.append("[foregroundmix]")
            filters.append("".join(mix_inputs) + f"amix=inputs={len(mix_inputs)}:duration=longest:dropout_transition=2,loudnorm=I=-16:LRA=11:TP=-1.5,alimiter=limit=0.95[aout]")
        subtitle_entries = []
        for meta in video_meta:
            if meta["subtitle"]:
                subtitle_entries.append((meta["start"], meta["start"] + meta["duration"], meta["subtitle"]))
        if subtitle_entries:
            srt = work / "captions.srt"
            srt.write_text("\n\n".join(f"{i+1}\n{_srt_time(start)} --> {_srt_time(end)}\n{text}" for i,(start,end,text) in enumerate(subtitle_entries)), encoding="utf-8")
            escaped = str(srt).replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")
            filters.append(f"[vout]subtitles=filename='{escaped}'[vfinal]")
            video_map = "[vfinal]"
        else:
            video_map = "[vout]"
        args.extend(["-filter_complex", ";".join(filters), "-map", video_map])
        if audio_labels:
            args.extend(["-map", "[aout]"])
        args.extend(["-c:v", "libx264", "-preset", settings.render_preset, "-crf", str(settings.render_crf), "-pix_fmt", "yuv420p", "-r", str(fps), "-movflags", "+faststart"])
        if audio_labels:
            args.extend(["-c:a", "aac", "-b:a", "192k"])
        else:
            args.append("-an")
        args.extend(["-t", f"{cursor:.3f}", str(output)])
        job.update({"status": "processing", "progress": 10, "message": "FFmpeg is assembling picture and sound.", "output_url": None})
        _write_job(job)
        result = subprocess.run(args, capture_output=True, text=True, timeout=settings.render_timeout, check=False)
        if result.returncode != 0:
            raise RenderError((result.stderr or "FFmpeg render failed.")[-1800:])
        if not output.exists() or output.stat().st_size < 1024:
            raise RenderError("FFmpeg completed without producing a valid output file.")
        output_reference = f"/media/renders/{job_id}.mp4"
        output_size = output.stat().st_size
        if use_remote_media():
            output_reference = upload_render_output(job.get("owner_id"), job_id, output)
            output.unlink(missing_ok=True)
        job.update({"status": "succeeded", "progress": 100, "message": "Film render completed.", "output_url": output_reference, "file_size_bytes": output_size, "duration_seconds": round(cursor, 2)})
    except subprocess.TimeoutExpired:
        job.update({"status": "failed", "message": "Render exceeded the configured time limit."})
    except Exception as exc:
        job.update({"status": "failed", "message": str(exc)[:2000]})
    finally:
        _write_job(job)


_RENDER_STOP = threading.Event()
_RENDER_LOG = logging.getLogger("hifield.render")


def _renew_render_lease_until_stopped(job_id: str, lease_token: str, stop_event: threading.Event) -> None:
    interval = max(5.0, min(60.0, settings.render_lease_seconds / 3))
    while not stop_event.wait(interval):
        try:
            if not renew_job_lease(job_id, lease_token):
                _RENDER_LOG.error("Render lease was lost for job %s; stale completion will be fenced.", job_id)
                return
        except Exception:
            _RENDER_LOG.exception("Could not renew render lease for job %s.", job_id)


def run_render_worker(stop_event=None) -> None:
    """Run the durable render queue in a dedicated process or managed thread."""
    stop_event = stop_event or _RENDER_STOP
    initialize_queue()
    while not stop_event.is_set():
        item = claim_next_job()
        if item is None:
            stop_event.wait(max(0.2, settings.render_poll_interval))
            continue
        payload = item["payload"]
        lease_stop = threading.Event()
        heartbeat = None
        if item.get("lease_token"):
            heartbeat = threading.Thread(
                target=_renew_render_lease_until_stopped,
                args=(item["job_id"], item["lease_token"], lease_stop),
                name="hifield-render-lease-heartbeat",
                daemon=True,
            )
            heartbeat.start()
        try:
            _run_render(item["job_id"], payload["edl"], payload["title"], payload["width"], payload["height"], payload["fps"])
        except Exception:
            # A stale cloud lease must not terminate the long-lived worker loop.
            stop_event.wait(1)
        finally:
            lease_stop.set()
            if heartbeat and heartbeat.is_alive():
                heartbeat.join(timeout=2)


_WORKER_THREAD = None
_WORKER_START_LOCK = threading.Lock()


def start_render_worker() -> None:
    global _WORKER_THREAD
    with _WORKER_START_LOCK:
        if _WORKER_THREAD and _WORKER_THREAD.is_alive():
            return
        _RENDER_STOP.clear()
        initialize_queue()
        _WORKER_THREAD = threading.Thread(target=run_render_worker, name="hifield-render-worker", daemon=True)
        _WORKER_THREAD.start()


def stop_render_worker(timeout: float = 240.0) -> None:
    global _WORKER_THREAD
    _RENDER_STOP.set()
    thread = _WORKER_THREAD
    if thread and thread.is_alive() and thread is not threading.current_thread():
        thread.join(timeout=max(0.1, timeout))
    if thread and not thread.is_alive():
        _WORKER_THREAD = None


def retry_render(job_id: str, user_id: str | None = None) -> dict:
    if not retry_job(job_id, user_id):
        raise RenderError("This render cannot be retried. It must be failed and below the retry limit.")
    return get_job(job_id, user_id)


def submit_render(edl: dict, title: str = "Hifield Film", width: int = 1920, height: int = 1080, fps: int = 24, owner_id: str | None = None) -> dict:
    clips = edl.get("clips")
    if not isinstance(clips, list) or not clips or len(clips) > _MAX_CLIPS:
        raise RenderError(f"EDL must contain between 1 and {_MAX_CLIPS} clips.")
    if width not in (1280, 1920) or height not in (720, 1080) or fps not in (24, 25, 30):
        raise RenderError("Choose a supported output profile: 720p/1080p at 24, 25 or 30 fps.")
    if len(title) > 160:
        raise RenderError("Film title is too long.")
    job_id = uuid.uuid4().hex
    job = {"job_id": job_id, "title": title, "owner_id": owner_id, "status": "queued", "progress": 0, "message": "Render queued.", "output_url": None, "created_at": time.time()}
    payload = {"edl": edl, "title": title, "width": width, "height": height, "fps": fps}
    return create_job(job, payload)


def get_render_status(job_id: str, user_id: str | None = None) -> dict:
    return get_job(job_id, user_id)
