"""Local sampled-frame visual quality checks for production-plan shot media."""
from __future__ import annotations

import json
import shutil
import subprocess
import uuid
from pathlib import Path
from PIL import Image, ImageStat, ImageFilter
from .config import settings

MEDIA_ROOT = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
MAX_BYTES = 2 * 1024 * 1024 * 1024
MAX_SECONDS = 1800


class QualityReviewError(ValueError):
    pass


def _resolve_video(url: str) -> Path:
    if not isinstance(url, str) or not url.startswith("/media/") or "?" in url or "#" in url:
        raise QualityReviewError("Only local Hifield /media/ video assets are accepted.")
    relative = url[len("/media/"):]
    if not relative or "\\" in relative or any(part in ("", ".", "..") for part in relative.split("/")):
        raise QualityReviewError("Invalid video media path.")
    path = (MEDIA_ROOT / relative).resolve()
    if MEDIA_ROOT not in path.parents or not path.is_file():
        raise QualityReviewError("A shot video is missing from the local media library.")
    if path.stat().st_size > MAX_BYTES:
        raise QualityReviewError("A shot video exceeds the 2 GB quality-review limit.")
    return path


def _probe(path: Path) -> dict:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise QualityReviewError("ffprobe is required for visual quality review.")
    try:
        result = subprocess.run(
            [ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
            capture_output=True, text=True, timeout=30, check=True,
        )
        data = json.loads(result.stdout)
        video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
        if not video:
            raise QualityReviewError("A shot asset contains no video stream.")
        duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
        width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        if duration <= 0 or duration > MAX_SECONDS or not width or not height:
            raise QualityReviewError("A shot has invalid duration or frame dimensions.")
        return {"duration_seconds": duration, "width": width, "height": height,
                "codec": video.get("codec_name", "unknown"),
                "fps": video.get("r_frame_rate", "unknown")}
    except QualityReviewError:
        raise
    except Exception as exc:
        raise QualityReviewError("Could not inspect a shot video with ffprobe.") from exc


def _frame_metrics(image_path: Path) -> dict:
    with Image.open(image_path) as source:
        image = source.convert("RGB").resize((320, 180))
    pixels = list(image.getdata())
    count = max(1, len(pixels))
    luminance = [(0.2126*r + 0.7152*g + 0.0722*b) for r, g, b in pixels]
    black_ratio = sum(value < 12 for value in luminance) / count
    mean_luma = sum(luminance) / count
    saturation = sum(max(p)-min(p) for p in pixels) / (count * 255)
    edges = image.convert("L").filter(ImageFilter.FIND_EDGES)
    sharpness = ImageStat.Stat(edges).var[0]
    return {"mean_luminance": round(mean_luma, 2), "black_pixel_ratio": round(black_ratio, 4),
            "mean_saturation": round(saturation, 4), "edge_variance": round(sharpness, 2)}


def inspect_shot(video_url: str, shot_id: str) -> dict:
    path = _resolve_video(video_url)
    metadata = _probe(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise QualityReviewError("FFmpeg is required for visual quality review.")
    sample_dir = (MEDIA_ROOT / "quality_frames" / uuid.uuid4().hex).resolve()
    sample_dir.mkdir(parents=True, exist_ok=True)
    samples = []
    findings = []
    try:
        for fraction in (0.1, 0.5, 0.9):
            timestamp = min(metadata["duration_seconds"] * fraction, max(0, metadata["duration_seconds"] - 0.05))
            target = sample_dir / f"frame_{len(samples)}.jpg"
            subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-ss", f"{timestamp:.3f}",
                 "-i", str(path), "-frames:v", "1", "-vf", "scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
                 "-y", str(target)],
                capture_output=True, text=True, timeout=45, check=True,
            )
            if not target.is_file():
                raise QualityReviewError("FFmpeg failed to extract a representative frame.")
            metrics = _frame_metrics(target)
            samples.append({"timestamp_seconds": round(timestamp, 2), **metrics})
        black = max(item["black_pixel_ratio"] for item in samples)
        if black >= 0.80:
            findings.append({"severity": "critical", "code": "predominantly_black_frame",
                             "message": "A sampled frame is predominantly black.",
                             "recommendation": "Replace or repair the shot, then run quality review again."})
        elif black >= 0.35:
            findings.append({"severity": "warning", "code": "possible_fade_or_black_frame",
                             "message": "A sampled frame contains an unusually large black region.",
                             "recommendation": "Check whether this is an intentional fade or an unwanted interruption."})
        if max(item["edge_variance"] for item in samples) < 3.0:
            findings.append({"severity": "warning", "code": "possible_blur",
                             "message": "All sampled frames have very low edge detail.",
                             "recommendation": "Inspect the source at full resolution; it may be intentionally soft or out of focus."})
        if min(metadata["width"], metadata["height"]) < 480:
            findings.append({"severity": "warning", "code": "low_resolution",
                             "message": "The source resolution is below 480 pixels on its shorter side.",
                             "recommendation": "Use a higher-resolution generation or source asset where possible."})
        return {"shot_id": shot_id, "video_url": video_url, "metadata": metadata,
                "samples": samples, "findings": findings, "status": "critical" if any(x["severity"] == "critical" for x in findings) else ("warning" if findings else "passed")}
    finally:
        for item in sample_dir.glob("*"):
            item.unlink(missing_ok=True)
        sample_dir.rmdir()


def inspect_plan_quality(plan_id: str, jobs: list[dict]) -> dict:
    if not jobs:
        raise QualityReviewError("Production plan has no shot jobs.")
    pending = [row for row in jobs if row.get("status") != "succeeded" or not (row.get("result") or {}).get("video_url")]
    if pending:
        raise QualityReviewError(f"All shots must finish successfully before quality review ({len(pending)} pending or missing).")
    reports = []
    for row in jobs:
        shot = row.get("payload", {}).get("shot") or {}
        shot_id = shot.get("shot_id") or row["id"]
        reports.append(inspect_shot(row["result"]["video_url"], shot_id))
    ordered = sorted(reports, key=lambda item: item["shot_id"])
    for previous, current in zip(ordered, ordered[1:]):
        a = sum(x["mean_luminance"] for x in previous["samples"]) / len(previous["samples"])
        b = sum(x["mean_luminance"] for x in current["samples"]) / len(current["samples"])
        delta = abs(a - b)
        if delta >= 35:
            current["findings"].append({"severity": "warning", "code": "adjacent_exposure_jump",
                "message": f"Large sampled brightness difference from {previous['shot_id']} ({delta:.1f} luma points).",
                "recommendation": "Review the cut and apply per-shot exposure or color matching if the change is unintended."})
            if current["status"] == "passed":
                current["status"] = "warning"
    critical = sum(1 for report in reports for finding in report["findings"] if finding["severity"] == "critical")
    warnings = sum(1 for report in reports for finding in report["findings"] if finding["severity"] == "warning")
    return {"review_id": uuid.uuid4().hex, "plan_id": plan_id, "shots_reviewed": len(reports),
            "critical_findings": critical, "warnings": warnings, "shots": reports,
            "status": "blocked" if critical else "awaiting_human_approval",
            "limitations": ["Only three representative frames per shot are sampled; brief defects between samples can be missed.",
                "Blur and black-frame thresholds are heuristic and may flag intentional creative choices.",
                "Exposure matching uses average sampled luminance, not scene-aware color science.",
                "This is a local technical preflight, not semantic composition review or a guarantee of visual quality."]}
