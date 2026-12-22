"""Optional YOLO + ByteTrack object tracking for shot-level spatial continuity.

Requires the optional tracking dependencies in engine/requirements-tracking.txt.
Track IDs are clip-local and must not be interpreted as persistent character identities.
"""
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

from .config import settings
from .video_continuity import _video_path, _duration


class MotionTrackingUnavailable(RuntimeError):
    pass


def track_video_motion(project_id: str, video_url: str, sample_fps: float = 2.0,
                       confidence: float = 0.35, max_frames: int = 300) -> dict:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(project_id)):
        raise ValueError("Invalid project identifier.")
    try:
        import cv2
        from ultralytics import YOLO
    except ImportError as exc:
        raise MotionTrackingUnavailable(
            "Install the optional dependencies with: pip install -r engine/requirements-tracking.txt"
        ) from exc

    path = _video_path(video_url)
    duration = _duration(path)
    if not 0.25 <= sample_fps <= 5:
        raise ValueError("sample_fps must be between 0.25 and 5.")
    capture = cv2.VideoCapture(str(path))
    if not capture.isOpened():
        raise ValueError("OpenCV could not open the supplied local video.")
    source_fps = capture.get(cv2.CAP_PROP_FPS) or 24.0
    frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    stride = max(1, int(round(source_fps / sample_fps)))
    estimated_samples = min(max_frames, (frame_count + stride - 1) // stride) if frame_count else max_frames
    model_name = settings.tracking_model
    try:
        model = YOLO(model_name)
    except Exception as exc:
        capture.release()
        raise MotionTrackingUnavailable(f"Could not load tracking model '{model_name}': {exc}") from exc

    run_id = uuid.uuid4().hex
    tracks = {}
    track_crops = {}
    sampled = 0
    frame_index = 0
    try:
        while sampled < max_frames:
            ok, frame = capture.read()
            if not ok:
                break
            if frame_index % stride == 0:
                timestamp = frame_index / source_fps
                try:
                    predictions = model.track(
                        frame, persist=True, tracker="bytetrack.yaml",
                        conf=confidence, verbose=False
                    )
                except Exception as exc:
                    raise MotionTrackingUnavailable(f"Object tracking failed at {timestamp:.2f}s: {exc}") from exc
                if predictions:
                    boxes = predictions[0].boxes
                    if boxes is not None and boxes.id is not None:
                        xyxy = boxes.xyxy.cpu().tolist()
                        ids = boxes.id.int().cpu().tolist()
                        confs = boxes.conf.cpu().tolist()
                        classes = boxes.cls.int().cpu().tolist()
                        height, width = frame.shape[:2]
                        for box, track_id, score, class_id in zip(xyxy, ids, confs, classes):
                            x1, y1, x2, y2 = box
                            item = tracks.setdefault(str(track_id), {
                                "track_id": int(track_id),
                                "class_id": int(class_id),
                                "class_name": model.names.get(int(class_id), str(class_id)),
                                "observations": []
                            })
                            item["observations"].append({
                                "time_seconds": round(timestamp, 3),
                                "bbox_xyxy_normalized": [round(x1/width,4), round(y1/height,4), round(x2/width,4), round(y2/height,4)],
                                "center_normalized": [round(((x1+x2)/2)/width,4), round(((y1+y2)/2)/height,4)],
                                "size_normalized": [round((x2-x1)/width,4), round((y2-y1)/height,4)],
                                "confidence": round(float(score),4)
                            })
                            previous = track_crops.get(str(track_id))
                            if previous is None or float(score) > previous["confidence"]:
                                pad_x, pad_y = (x2-x1)*0.12, (y2-y1)*0.12
                                left, top = max(0,int(x1-pad_x)), max(0,int(y1-pad_y))
                                right, bottom = min(width,int(x2+pad_x)), min(height,int(y2+pad_y))
                                crop = frame[top:bottom, left:right]
                                if crop.size:
                                    track_crops[str(track_id)] = {"image": crop.copy(), "confidence": float(score), "time_seconds": round(timestamp,3)}
                sampled += 1
            frame_index += 1
    finally:
        capture.release()

    crop_root = (Path(__file__).resolve().parent.parent / settings.media_dir / "tracking_crops" / str(project_id) / run_id).resolve()
    crop_root.mkdir(parents=True, exist_ok=True)
    summaries = []
    for track in tracks.values():
        observations = track["observations"]
        if not observations:
            continue
        first, last = observations[0], observations[-1]
        start_xy, end_xy = first["center_normalized"], last["center_normalized"]
        crop_info = track_crops.get(str(track["track_id"]))
        if crop_info is not None:
            import cv2
            crop_name = "track_" + str(track["track_id"]) + ".jpg"
            cv2.imwrite(str(crop_root / crop_name), crop_info["image"])
            track["representative_image_url"] = f"/media/tracking_crops/{project_id}/{run_id}/{crop_name}"
            track["representative_frame_seconds"] = crop_info["time_seconds"]
        track["summary"] = {
            "first_seen_seconds": first["time_seconds"],
            "last_seen_seconds": last["time_seconds"],
            "observations": len(observations),
            "net_displacement_normalized": [round(end_xy[0]-start_xy[0],4), round(end_xy[1]-start_xy[1],4)],
            "first_bbox": first["bbox_xyxy_normalized"],
            "last_bbox": last["bbox_xyxy_normalized"]
        }
        summaries.append(track)

    summaries.sort(key=lambda item: item["summary"]["first_seen_seconds"])
    report = {
        "tracking_id": run_id,
        "project_id": project_id,
        "video_url": video_url,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": model_name,
        "tracker": "ByteTrack",
        "duration_seconds": round(duration, 2),
        "source_fps": round(source_fps, 3),
        "sampling_fps": round(sample_fps, 3),
        "frames_sampled": sampled,
        "frame_limit_reached": sampled >= max_frames and frame_index < frame_count,
        "objects_tracked": len(summaries),
        "tracks": summaries,
        "limitations": [
            "Track IDs are local to this clip; representative crops are appearance evidence only and do not establish identity until cross-shot verification.",
            "Sampling can miss fast movement between processed frames. Increase sampling_fps for faster action, within the configured limits.",
            "Bounding boxes and normalized trajectories are estimates; camera movement changes screen-space positions.",
            "Cross-shot character identity requires the separate visual re-identification step; this report alone does not establish identity or 3D world coordinates."
        ]
    }
    root = (Path(__file__).resolve().parent.parent / settings.media_dir / "tracking_reports" / str(project_id)).resolve()
    root.mkdir(parents=True, exist_ok=True)
    report["report_url"] = f"/media/tracking_reports/{project_id}/{run_id}.json"
    destination = root / f"{run_id}.json"
    destination.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    return report


def list_motion_tracking_reports(project_id: str) -> list[dict]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", str(project_id)):
        raise ValueError("Invalid project identifier.")
    root = (Path(__file__).resolve().parent.parent / settings.media_dir / "tracking_reports" / str(project_id)).resolve()
    if not root.exists():
        return []
    reports = []
    for path in sorted(root.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True)[:30]:
        try:
            reports.append(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, json.JSONDecodeError):
            continue
    return reports
