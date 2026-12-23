"""Deterministic cinematic camera path planning for Hifield virtual production."""
from __future__ import annotations

import math
import uuid
from typing import Any


class CameraDirectorError(ValueError):
    pass


MOVES = {"dolly_in", "dolly_out", "truck_left", "truck_right", "crane_up", "crane_down", "orbit", "tracking", "push_pull"}


def _finite(value: Any, label: str, low: float, high: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise CameraDirectorError(f"{label} must be numeric.") from exc
    if not math.isfinite(number) or not low <= number <= high:
        raise CameraDirectorError(f"{label} must be between {low} and {high}.")
    return number


def _actor_position_at(actor: dict[str, Any], seconds: float) -> tuple[float, float]:
    fallback = actor.get("initial_stage_position") or {}
    fallback_x = _finite(fallback.get("x", 0), "actor x", -100, 100)
    fallback_z = _finite(fallback.get("z", 0), "actor z", -100, 100)
    frames = []
    for frame in actor.get("keyframes") or []:
        if not isinstance(frame, dict) or not isinstance(frame.get("stage_position"), dict):
            continue
        position = frame["stage_position"]
        frames.append({
            "time_seconds": _finite(frame.get("time_seconds", 0), "actor keyframe time", 0, 600),
            "stage_position": {
                "x": _finite(position.get("x", fallback_x), "actor x", -100, 100),
                "z": _finite(position.get("z", fallback_z), "actor z", -100, 100),
            },
        })
    frames.sort(key=lambda frame: frame["time_seconds"])
    if not frames:
        return (fallback_x, fallback_z)
    before, after = frames[0], frames[-1]
    for frame in frames:
        if float(frame.get("time_seconds", 0)) <= seconds:
            before = frame
        if float(frame.get("time_seconds", 0)) >= seconds:
            after = frame
            break
    a = before.get("stage_position") or fallback
    b = after.get("stage_position") or a
    ta = float(before.get("time_seconds", 0))
    tb = float(after.get("time_seconds", ta))
    mix = 0.0 if tb <= ta else max(0.0, min(1.0, (seconds - ta) / (tb - ta)))
    return (
        float(a.get("x", 0)) + (float(b.get("x", 0)) - float(a.get("x", 0))) * mix,
        float(a.get("z", 0)) + (float(b.get("z", 0)) - float(a.get("z", 0))) * mix,
    )


def _subject_center_at(choreography: dict[str, Any], seconds: float) -> tuple[float, float, float]:
    positions = [_actor_position_at(actor, seconds) for actor in choreography.get("actors", [])]
    if not positions:
        return (0.0, 1.15, 0.0)
    return (
        sum(point[0] for point in positions) / len(positions),
        1.15,
        sum(point[1] for point in positions) / len(positions),
    )


def build_camera_path(
    choreography: dict[str, Any], movement: str = "dolly_in",
    duration_seconds: float | None = None, start_fov: float = 42,
    end_fov: float | None = None, focus_distance: float = 6.0,
) -> dict[str, Any]:
    if not isinstance(choreography, dict) or choreography.get("format") != "hifield_multi_character_choreography_v1":
        raise CameraDirectorError("Provide a Hifield multi-character choreography document.")
    actors = choreography.get("actors")
    if not isinstance(actors, list) or not 1 <= len(actors) <= 4:
        raise CameraDirectorError("Camera planning supports 1–4 choreography actors.")
    if movement not in MOVES:
        raise CameraDirectorError(f"Unsupported camera movement. Choose: {', '.join(sorted(MOVES))}.")
    scene_duration = _finite(duration_seconds if duration_seconds is not None else choreography.get("duration_seconds", 5),
                              "duration_seconds", 0.5, 600)
    fps = choreography.get("fps", 24)
    if isinstance(fps, bool) or not isinstance(fps, int) or fps not in (12, 24, 30, 60):
        raise CameraDirectorError("Choreography FPS must be 12, 24, 30 or 60.")
    start_fov = _finite(start_fov, "start_fov", 18, 90)
    end_fov = _finite(end_fov if end_fov is not None else (start_fov - 5 if movement in {"dolly_in", "push_pull"} else start_fov),
                       "end_fov", 18, 90)
    focus_distance = _finite(focus_distance, "focus_distance", 0.5, 100)
    start_center = _subject_center_at(choreography, 0)
    mid_center = _subject_center_at(choreography, scene_duration * 0.5)
    end_center = _subject_center_at(choreography, scene_duration)
    spread = max(
        (math.hypot(_actor_position_at(actor, 0)[0] - start_center[0],
                    _actor_position_at(actor, 0)[1] - start_center[2]) for actor in actors),
        default=0,
    )
    base_distance = max(4.5, 6.0 + spread)
    start_offset = [base_distance * 0.45, 1.85, base_distance]
    end_offset = list(start_offset)
    target_start = list(start_center)
    target_mid = list(mid_center)
    target_end = list(end_center)
    if movement == "dolly_in":
        end_offset = [base_distance * 0.22, 1.40, base_distance * 0.62]
    elif movement == "dolly_out":
        start_offset = [base_distance * 0.22, 1.40, base_distance * 0.62]
        end_offset = [base_distance * 0.55, 2.35, base_distance * 1.35]
    elif movement == "truck_left":
        end_offset[0] -= 3.0
        target_end[0] -= 0.65
    elif movement == "truck_right":
        end_offset[0] += 3.0
        target_end[0] += 0.65
    elif movement == "crane_up":
        end_offset[1] += 2.6
        target_end[1] += 0.35
    elif movement == "crane_down":
        end_offset[1] = max(0.15, end_offset[1] - 1.5)
        target_end[1] -= 0.25
    elif movement == "orbit":
        end_offset = [-base_distance * 0.8, 1.95, base_distance * 0.45]
    elif movement == "tracking":
        end_offset = [start_offset[0] - 1.5, start_offset[1], base_distance * 0.85]
    elif movement == "push_pull":
        end_offset = [base_distance * 0.9, 1.85, base_distance * 1.5]
    start = [start_center[i] + start_offset[i] for i in range(3)]
    midpoint = [mid_center[i] + (start_offset[i] + end_offset[i]) / 2 for i in range(3)]
    end = [end_center[i] + end_offset[i] for i in range(3)]
    keyframes = [
        {"time_seconds": 0.0, "position": [round(v, 4) for v in start],
         "target": [round(v, 4) for v in target_start], "fov": start_fov},
        {"time_seconds": round(scene_duration * 0.5, 4), "position": [round(v, 4) for v in midpoint],
         "target": [round(v, 4) for v in target_mid], "fov": round((start_fov + end_fov) / 2, 3)},
        {"time_seconds": scene_duration, "position": [round(v, 4) for v in end],
         "target": [round(v, 4) for v in target_end], "fov": end_fov},
    ]
    return {
        "format": "hifield_camera_path_v1",
        "path_id": uuid.uuid4().hex,
        "movement": movement,
        "fps": fps,
        "duration_seconds": scene_duration,
        "focus_distance_metres": focus_distance,
        "focus_mode": "fixed_distance_advisory",
        "keyframes": keyframes,
        "camera_notes": {
            "lens_start_mm_equivalent": round(36 / (2 * math.tan(math.radians(start_fov / 2))), 1),
            "lens_end_mm_equivalent": round(36 / (2 * math.tan(math.radians(end_fov / 2))), 1),
            "movement_description": movement.replace("_", " ").title(),
            "subject_center": [round(start_center[0], 4), round(start_center[1], 4), round(start_center[2], 4)],
        },
        "limitations": [
            "This is a deterministic virtual camera blocking path based on interpolated actor positions at start, midpoint and end, not an AI cinematographer's semantic shot decision.",
            "Focus distance is metadata only; depth-of-field rendering and live focus pulling are not enabled in the Stage renderer.",
            "Camera paths interpolate position, look target and field of view; collision avoidance, occlusion-aware framing and physical camera rigs are not simulated.",
            "Review the path in the 3D Stage and adjust or capture new keyframes before production use.",
        ],
    }


def validate_camera_path(data: dict[str, Any]) -> dict[str, Any]:
    if not isinstance(data, dict) or data.get("format") != "hifield_camera_path_v1":
        raise CameraDirectorError("Invalid Hifield camera path format.")
    frames = data.get("keyframes")
    if not isinstance(frames, list) or not 2 <= len(frames) <= 200:
        raise CameraDirectorError("Camera path requires 2–200 keyframes.")
    duration = _finite(data.get("duration_seconds"), "duration_seconds", 0.5, 600)
    fps_value = data.get("fps", 24)
    if isinstance(fps_value, bool) or not isinstance(fps_value, int) or fps_value not in (12, 24, 30, 60):
        raise CameraDirectorError("fps must be 12, 24, 30 or 60.")
    normalized = []
    previous = -1.0
    for frame in frames:
        if not isinstance(frame, dict):
            raise CameraDirectorError("Each camera keyframe must be an object.")
        time = _finite(frame.get("time_seconds"), "time_seconds", 0, duration)
        if time <= previous:
            raise CameraDirectorError("Camera keyframes must be strictly time-ordered.")
        previous = time
        vectors = {}
        for field in ("position", "target"):
            vector = frame.get(field)
            if not isinstance(vector, list) or len(vector) != 3:
                raise CameraDirectorError(f"{field} must be a 3D vector.")
            vectors[field] = [round(_finite(v, field, -100, 100), 4) for v in vector]
        normalized.append({"time_seconds": time, **vectors, "fov": _finite(frame.get("fov", 42), "fov", 18, 90)})
    if abs(normalized[0]["time_seconds"]) > 1e-4:
        raise CameraDirectorError("Camera path must begin at time zero.")
    if abs(normalized[-1]["time_seconds"] - duration) > 1e-3:
        raise CameraDirectorError("Final camera keyframe must cover the full path duration.")
    for frame in normalized:
        if math.dist(frame["position"], frame["target"]) < 0.05:
            raise CameraDirectorError("Camera position must remain distinct from its look target.")
    result = dict(data)
    result["fps"] = fps_value
    result["duration_seconds"] = duration
    result["keyframes"] = normalized
    if "focus_distance_metres" in result:
        result["focus_distance_metres"] = _finite(result["focus_distance_metres"], "focus_distance_metres", 0.5, 100)
    return result
