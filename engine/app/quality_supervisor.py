"""Temporal technical quality supervision for local Hifield film assets.

Uses bounded FFmpeg frame sampling and Pillow metrics. Results are heuristics,
not semantic judgements or a substitute for human review.
"""
from __future__ import annotations

import json
import math
import shutil
import subprocess
import uuid
from fractions import Fraction
from pathlib import Path
from PIL import Image, ImageStat, ImageFilter, ImageChops
from .config import settings
from .semantic_quality import review_semantic_quality

MEDIA_ROOT = (Path(__file__).resolve().parent.parent / settings.media_dir).resolve()
MAX_BYTES = 2 * 1024 * 1024 * 1024
MAX_SECONDS = 1800
MAX_SAMPLES = 240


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
        result = subprocess.run([ffprobe, "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)],
                                capture_output=True, text=True, timeout=30, check=True)
        data = json.loads(result.stdout)
        video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
        audio = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
        if not video:
            raise QualityReviewError("A shot asset contains no video stream.")
        duration = float(data.get("format", {}).get("duration") or video.get("duration") or 0)
        width, height = int(video.get("width") or 0), int(video.get("height") or 0)
        if duration <= 0 or duration > MAX_SECONDS or not width or not height:
            raise QualityReviewError("A shot has invalid duration or frame dimensions.")
        return {"duration_seconds": duration, "width": width, "height": height,
                "aspect_ratio": round(width / height, 4), "codec": video.get("codec_name", "unknown"),
                "fps": video.get("avg_frame_rate") or video.get("r_frame_rate", "unknown"),
                "has_audio": audio is not None}
    except QualityReviewError:
        raise
    except Exception as exc:
        raise QualityReviewError("Could not inspect a shot video with ffprobe.") from exc


def _frame_metrics(image_path: Path) -> dict:
    with Image.open(image_path) as source:
        image = source.convert("RGB").resize((320, 180))
    pixels = list(image.getdata())
    count = max(1, len(pixels))
    luminance = [0.2126*r + 0.7152*g + 0.0722*b for r, g, b in pixels]
    black_ratio = sum(value < 12 for value in luminance) / count
    mean_luma = sum(luminance) / count
    saturation = sum(max(p)-min(p) for p in pixels) / (count * 255)
    gray = image.convert("L")
    edges = gray.filter(ImageFilter.FIND_EDGES)
    sharpness = ImageStat.Stat(edges).var[0]
    smooth = gray.filter(ImageFilter.GaussianBlur(radius=1.2))
    residual = ImageChops.difference(gray, smooth)
    noise = ImageStat.Stat(residual).var[0]
    edge_pixels = list(edges.getdata())
    edge_total = sum(edge_pixels) or 1
    width, height = image.size
    center_x = sum((i % width) * value for i, value in enumerate(edge_pixels)) / edge_total / width
    center_y = sum((i // width) * value for i, value in enumerate(edge_pixels)) / edge_total / height
    thirds_distance = min(abs(center_x - 1/3), abs(center_x - 2/3), abs(center_y - 1/3), abs(center_y - 2/3))
    return {"mean_luminance": round(mean_luma, 2), "black_pixel_ratio": round(black_ratio, 4),
            "mean_saturation": round(saturation, 4), "edge_variance": round(sharpness, 2),
            "high_frequency_residual": round(noise, 2),
            "edge_centroid": [round(center_x, 3), round(center_y, 3)],
            "edge_centroid_thirds_distance": round(thirds_distance, 3)}


def _estimate_global_translation(previous: Path, current: Path) -> dict:
    """Estimate coarse whole-frame translation; actors and cuts can confound it."""
    with Image.open(previous) as a, Image.open(current) as b:
        first = a.convert("L").resize((64, 36))
        second = b.convert("L").resize((64, 36))
    best = (0, 0)
    best_error = float("inf")
    for dy in range(-3, 4):
        for dx in range(-3, 4):
            left, top = max(0, dx), max(0, dy)
            right, bottom = min(64, 64 + dx), min(36, 36 + dy)
            if right <= left or bottom <= top:
                continue
            a_crop = first.crop((left, top, right, bottom))
            b_crop = second.crop((left-dx, top-dy, right-dx, bottom-dy))
            error = ImageStat.Stat(ImageChops.difference(a_crop, b_crop)).mean[0]
            if error < best_error:
                best_error, best = error, (dx, dy)
    return {"x": best[0], "y": best[1], "magnitude": round(math.hypot(*best), 2),
            "match_error": round(best_error, 2)}


def _dense_optical_flow(previous: Path, current: Path) -> dict:
    """Optional Farneback flow summary at 160x90; vectors are pixels per sample."""
    try:
        import cv2
        import numpy as np
    except ImportError:
        return {"available": False, "reason": "Install engine/requirements-quality-advanced.txt to enable dense optical flow."}
    with Image.open(previous) as a, Image.open(current) as b:
        first = np.asarray(a.convert("L").resize((160, 90)), dtype=np.uint8)
        second = np.asarray(b.convert("L").resize((160, 90)), dtype=np.uint8)
    flow = cv2.calcOpticalFlowFarneback(first, second, None, 0.5, 3, 15, 3, 5, 1.2, 0)
    dx, dy = flow[..., 0], flow[..., 1]
    magnitude = np.sqrt(dx * dx + dy * dy)
    median_dx, median_dy = float(np.median(dx)), float(np.median(dy))
    residual = np.sqrt((dx - median_dx) ** 2 + (dy - median_dy) ** 2)
    return {"available": True, "global_dx": round(median_dx, 3), "global_dy": round(median_dy, 3),
        "global_magnitude": round(math.hypot(median_dx, median_dy), 3),
        "median_magnitude": round(float(np.median(magnitude)), 3),
        "p95_magnitude": round(float(np.percentile(magnitude, 95)), 3),
        "local_motion_residual": round(float(np.median(residual)), 3),
        "motion_coherence": round(float(np.mean(residual < 1.5)), 3)}


def _temporal_metrics(samples: list[dict]) -> dict:
    if not samples:
        return {"luminance_stddev": 0, "max_luminance_step": 0, "flicker_score": 0,
                "frame_difference_mean": 0, "frame_difference_spikes": 0}
    values = [float(x["mean_luminance"]) for x in samples]
    steps = [values[i] - values[i-1] for i in range(1, len(values))]
    abs_steps = [abs(x) for x in steps]
    alternating = sum(1 for a, b in zip(steps, steps[1:]) if a * b < 0 and abs(a) > 8 and abs(b) > 8)
    diffs = [float(x.get("frame_difference", 0)) for x in samples[1:]]
    shifts = [x.get("global_translation", {}) for x in samples[1:]]
    flows = [x.get("optical_flow", {}) for x in samples[1:] if x.get("optical_flow", {}).get("available")]
    flow_vectors = [(float(x["global_dx"]), float(x["global_dy"])) for x in flows]
    flow_vector_changes = [math.hypot(flow_vectors[i][0]-flow_vectors[i-1][0], flow_vectors[i][1]-flow_vectors[i-1][1])
                           for i in range(1, len(flow_vectors))]
    magnitudes = [float(x.get("magnitude", 0)) for x in shifts]
    vectors = [(float(x.get("x", 0)), float(x.get("y", 0))) for x in shifts]
    shift_changes = [math.hypot(vectors[i][0]-vectors[i-1][0], vectors[i][1]-vectors[i-1][1])
                     for i in range(1, len(vectors))]
    return {"luminance_stddev": round(math.sqrt(sum((x-sum(values)/len(values))**2 for x in values)/len(values)), 2),
            "max_luminance_step": round(max(abs_steps, default=0), 2),
            "flicker_score": round(alternating / max(1, len(steps)-1), 3),
            "frame_difference_mean": round(sum(diffs)/len(diffs), 2) if diffs else 0,
            "frame_difference_spikes": sum(1 for x in diffs if x > 35),
            "estimated_global_translation_mean": round(sum(magnitudes)/len(magnitudes), 2) if magnitudes else 0,
            "estimated_global_translation_max": round(max(magnitudes, default=0), 2),
            "global_motion_jitter": round(math.sqrt(sum(x*x for x in shift_changes)/len(shift_changes)), 2) if shift_changes else 0,
            "optical_flow_pairs": len(flows),
            "optical_flow_global_motion_mean": round(sum(x["global_magnitude"] for x in flows)/len(flows), 3) if flows else None,
            "optical_flow_local_motion_mean": round(sum(x["local_motion_residual"] for x in flows)/len(flows), 3) if flows else None,
            "optical_flow_p95_mean": round(sum(x["p95_magnitude"] for x in flows)/len(flows), 3) if flows else None,
            "optical_flow_motion_coherence": round(sum(x["motion_coherence"] for x in flows)/len(flows), 3) if flows else None,
            "optical_flow_jitter": round(math.sqrt(sum(x*x for x in flow_vector_changes)/len(flow_vector_changes)), 3) if flow_vector_changes else 0}


def _shot_findings(metadata: dict, samples: list[dict], temporal: dict) -> list[dict]:
    findings = []
    black = max((item["black_pixel_ratio"] for item in samples), default=0)
    if black >= 0.80:
        findings.append({"severity": "critical", "code": "predominantly_black_frame",
            "message": "A sampled frame is predominantly black.",
            "recommendation": "Inspect the timestamp and replace or repair the shot if the black frame is unintended."})
    elif black >= 0.35:
        findings.append({"severity": "warning", "code": "possible_fade_or_black_frame",
            "message": "A sampled frame contains an unusually large black region.",
            "recommendation": "Check whether this is an intentional fade or an unwanted interruption."})
    if samples and max(x["edge_variance"] for x in samples) < 3:
        findings.append({"severity": "warning", "code": "possible_blur",
            "message": "All sampled frames have very low edge detail.",
            "recommendation": "Inspect full-resolution frames; consider a sharper source or restrained sharpening if blur is unintended."})
    if samples and sum(x["high_frequency_residual"] for x in samples)/len(samples) > 420:
        findings.append({"severity": "warning", "code": "possible_noise_or_grain",
            "message": "Frames contain unusually high high-frequency image variation.",
            "recommendation": "Inspect at delivery resolution; apply restrained denoising only if the texture is unwanted."})
    if min(metadata["width"], metadata["height"]) < 480:
        findings.append({"severity": "warning", "code": "low_resolution",
            "message": "The source resolution is below 480 pixels on its shorter side.",
            "recommendation": "Use a higher-resolution generation or source asset where possible."})
    if temporal["flicker_score"] >= 0.65 and temporal["max_luminance_step"] >= 18:
        findings.append({"severity": "warning", "code": "possible_exposure_flicker",
            "message": "Repeated alternating brightness changes suggest possible exposure flicker.",
            "recommendation": "Review the sampled sequence; stabilize exposure or regenerate if the flicker is not intentional."})
    elif temporal["max_luminance_step"] >= 45:
        findings.append({"severity": "warning", "code": "large_temporal_luminance_jump",
            "message": "A large brightness change occurs between sampled frames.",
            "recommendation": "Inspect the timestamp; this may be a lighting change, edit, flash or exposure discontinuity."})
    if temporal["global_motion_jitter"] >= 3.5 and temporal["frame_difference_spikes"] > max(2, len(samples)//10):
        findings.append({"severity": "warning", "code": "unstable_global_motion",
            "message": "Coarse whole-frame translation estimates change abruptly across sampled frames.",
            "recommendation": "Review for unwanted camera shake or unstable generated motion; intentional handheld movement may produce the same signal."})
    if temporal.get("optical_flow_pairs", 0) >= 2:
        if temporal.get("optical_flow_jitter", 0) >= 4 and temporal.get("optical_flow_motion_coherence", 0) >= 0.45:
            findings.append({"severity": "warning", "code": "optical_flow_camera_shake",
                "message": "Dense optical flow indicates changing coherent whole-frame motion between samples.",
                "recommendation": "Inspect for unintended camera shake. Intentional handheld motion, rapid reframing and scene cuts can trigger this indicator."})
        if temporal.get("optical_flow_local_motion_mean", 0) >= 5:
            findings.append({"severity": "info", "code": "high_local_motion",
                "message": "Dense optical flow detects substantial local movement beyond the dominant global motion.",
                "recommendation": "Review fast actor movement, deformation or generated motion for temporal artifacts."})
    if temporal["frame_difference_spikes"] > max(2, len(samples)//8):
        findings.append({"severity": "warning", "code": "irregular_frame_change",
            "message": "Several sampled frame transitions have unusually large visual differences.",
            "recommendation": "Review for unintended cuts, flashes, abrupt camera changes or generation instability."})
    return findings


def _extract_samples(path: Path, duration: float, ffmpeg: str, sample_dir: Path) -> list[dict]:
    rate = max(3.0 / duration, min(1.0, MAX_SAMPLES / duration))
    pattern = sample_dir / "frame_%04d.jpg"
    try:
        subprocess.run([ffmpeg, "-hide_banner", "-loglevel", "error", "-i", str(path),
            "-vf", f"fps={rate:.6f},scale=320:180:force_original_aspect_ratio=decrease,pad=320:180:(ow-iw)/2:(oh-ih)/2",
            "-frames:v", str(MAX_SAMPLES), "-q:v", "3", "-y", str(pattern)],
            capture_output=True, text=True, timeout=240, check=True)
    except Exception as exc:
        raise QualityReviewError("FFmpeg could not extract the bounded temporal frame sample.") from exc
    paths = sorted(sample_dir.glob("frame_*.jpg"))
    if len(paths) < 1:
        raise QualityReviewError("FFmpeg did not produce any analyzable frames.")
    samples = []
    previous = None
    for index, frame_path in enumerate(paths):
        metrics = _frame_metrics(frame_path)
        if previous is None:
            difference = 0.0
        else:
            with Image.open(previous) as a, Image.open(frame_path) as b:
                diff = ImageChops.difference(a.convert("L").resize((160, 90)), b.convert("L").resize((160, 90)))
                difference = ImageStat.Stat(diff).mean[0]
        metrics["frame_difference"] = round(difference, 2)
        metrics["global_translation"] = _estimate_global_translation(previous, frame_path) if previous else {"x": 0, "y": 0, "magnitude": 0, "match_error": 0}
        metrics["optical_flow"] = _dense_optical_flow(previous, frame_path) if previous else {"available": False, "reason": "First frame has no preceding sample."}
        metrics["timestamp_seconds"] = round(min(index / rate, duration), 2)
        samples.append(metrics)
        previous = frame_path
    return samples


def inspect_shot(video_url: str, shot_id: str) -> dict:
    path = _resolve_video(video_url)
    metadata = _probe(path)
    ffmpeg = shutil.which(settings.ffmpeg_path) or shutil.which("ffmpeg")
    if not ffmpeg:
        raise QualityReviewError("FFmpeg is required for visual quality review.")
    sample_dir = (MEDIA_ROOT / "quality_frames" / uuid.uuid4().hex).resolve()
    sample_dir.mkdir(parents=True, exist_ok=True)
    try:
        samples = _extract_samples(path, metadata["duration_seconds"], ffmpeg, sample_dir)
        temporal = _temporal_metrics(samples)
        findings = _shot_findings(metadata, samples, temporal)
        if not metadata["has_audio"]:
            findings.append({"severity": "info", "code": "no_source_audio",
                "message": "The video has no embedded audio stream.",
                "recommendation": "Confirm that dialogue, music and sound effects are supplied on the film audio tracks."})
        score = max(0, 100 - 40*sum(x["severity"] == "critical" for x in findings)
                    - 8*sum(x["severity"] == "warning" for x in findings))
        return {"shot_id": shot_id, "video_url": video_url, "metadata": metadata,
            "samples_analyzed": len(samples), "temporal_metrics": temporal,
            "quality_score": score, "samples": samples, "findings": findings,
            "status": "critical" if any(x["severity"] == "critical" for x in findings)
                      else ("warning" if any(x["severity"] == "warning" for x in findings) else "passed")}
    finally:
        for item in sample_dir.glob("*"):
            item.unlink(missing_ok=True)
        sample_dir.rmdir()


def _source_manifest(jobs: list[dict]) -> list[dict]:
    manifest = []
    for row in jobs:
        url = (row.get("result") or {}).get("video_url")
        path = _resolve_video(url)
        stat = path.stat()
        manifest.append({"job_id": row["id"],
            "shot_id": (row.get("payload", {}).get("shot") or {}).get("shot_id") or row["id"],
            "video_url": url, "updated_at": row.get("updated_at"),
            "media_size_bytes": stat.st_size, "media_modified_ns": stat.st_mtime_ns})
    return manifest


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
        report = inspect_shot(row["result"]["video_url"], shot_id)
        if settings.quality_vision_enabled and len(reports) < settings.quality_vision_max_shots:
            try:
                report["semantic_review"] = review_semantic_quality(_resolve_video(row["result"]["video_url"]), shot)
            except Exception as exc:
                report["semantic_review"] = {"status": "unavailable", "reason": str(exc)[:300]}
        else:
            report["semantic_review"] = {"status": "disabled" if not settings.quality_vision_enabled else "skipped_limit",
                "reason": "Vision-model review is disabled." if not settings.quality_vision_enabled else
                          f"Per-review limit reached ({settings.quality_vision_max_shots} shots)."}
        reports.append(report)
    for previous, current in zip(reports, reports[1:]):
        a = sum(x["mean_luminance"] for x in previous["samples"]) / len(previous["samples"])
        b = sum(x["mean_luminance"] for x in current["samples"]) / len(current["samples"])
        luma_delta = abs(a-b)
        sat_a = sum(x["mean_saturation"] for x in previous["samples"]) / len(previous["samples"])
        sat_b = sum(x["mean_saturation"] for x in current["samples"]) / len(current["samples"])
        sat_delta = abs(sat_a-sat_b)
        if luma_delta >= 35 or sat_delta >= 0.28:
            current["findings"].append({"severity": "warning", "code": "adjacent_color_match",
                "message": f"Adjacent shot average luma differs by {luma_delta:.1f} points and saturation by {sat_delta:.2f}.",
                "recommendation": "Compare both shots on a calibrated display; adjust per-shot brightness, contrast or saturation only if the change is unintended."})
            if current["status"] == "passed":
                current["status"] = "warning"
            current["quality_score"] = max(0, current["quality_score"]-8)
    for previous, current in zip(reports, reports[1:]):
        ratio_delta = abs(previous["metadata"]["aspect_ratio"] - current["metadata"]["aspect_ratio"])
        if ratio_delta > 0.04:
            current["findings"].append({"severity": "warning", "code": "aspect_ratio_mismatch",
                "message": f"Adjacent shots have different source aspect ratios ({previous['metadata']['aspect_ratio']} vs {current['metadata']['aspect_ratio']}).",
                "recommendation": "Check framing and crop consistency before final delivery."})
            current["status"] = "warning" if current["status"] == "passed" else current["status"]
            current["quality_score"] = max(0, current["quality_score"]-8)
        try:
            previous_fps = float(Fraction(previous["metadata"]["fps"]))
            current_fps = float(Fraction(current["metadata"]["fps"]))
        except (ValueError, ZeroDivisionError):
            previous_fps = current_fps = 0
        if previous_fps and current_fps and abs(previous_fps-current_fps) > 2:
            current["findings"].append({"severity": "warning", "code": "frame_rate_mismatch",
                "message": f"Adjacent shots use different frame rates ({previous_fps:.2f} vs {current_fps:.2f} fps).",
                "recommendation": "Review motion cadence and conform the clips to the intended project frame rate."})
            current["status"] = "warning" if current["status"] == "passed" else current["status"]
            current["quality_score"] = max(0, current["quality_score"]-8)
    critical = sum(1 for report in reports for finding in report["findings"] if finding["severity"] == "critical")
    warnings = sum(1 for report in reports for finding in report["findings"] if finding["severity"] == "warning")
    semantic_warnings = sum(1 for report in reports
        for finding in (report.get("semantic_review") or {}).get("findings", [])
        if finding.get("severity") == "warning")
    semantic_completed = sum(1 for report in reports
        if (report.get("semantic_review") or {}).get("status") == "completed")
    average_score = round(sum(x["quality_score"] for x in reports)/len(reports))
    return {"review_id": uuid.uuid4().hex, "plan_id": plan_id, "shots_reviewed": len(reports),
        "frames_analyzed": sum(x["samples_analyzed"] for x in reports),
        "average_quality_score": average_score, "critical_findings": critical, "warnings": warnings,
        "semantic_reviews_completed": semantic_completed, "semantic_warnings": semantic_warnings,
        "semantic_review_enabled": settings.quality_vision_enabled,
        "shots": reports, "source_manifest": _source_manifest(jobs),
        "status": "blocked" if critical else "awaiting_human_approval",
        "limitations": ["Temporal analysis samples at up to 1 frame per second, capped at 240 frames per shot; shorter defects can still be missed.",
            "Noise, blur, flicker and image-difference thresholds are heuristic and may flag intentional grain, motion, lighting changes or cuts.",
            "Composition reports describe edge distribution and visual balance proxies; they do not identify subjects or understand narrative intent.",
            "Frame differences do not distinguish camera movement from actor movement or an edit. Optical flow is diagnostic only and does not stabilize footage.",
            "Optional vision-model semantic findings are probabilistic, can miss or misinterpret artifacts, are not blocking and require human verification. Only a bounded number of shots are reviewed per run.",
            "Quality scores are technical screening indicators, not an objective measure of cinematic quality. Human review remains required."]}
