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


def _actor_center(choreography: dict[str, Any]) -> tuple[float, float, float]:
    actors = choreography.get("actors") or []
    positions = []
    for actor in actors:
        frames = actor.get("keyframes") or []
        if frames:
            pos = frames[0].get("stage_position") or actor.get("initial_stage_position") or {}
        else:
            pos = actor.get("initial_stage_position") or {}
        positions.append((float(pos.get("x", 0)), 0.0, float(pos.get("z", 0))))
    if not positions:
        return (0.0, 0.0, 0.0)
    return tuple(sum(p[i] for p in positions) / len(positions) for i in range(3))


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
    start_fov = _finite(start_fov, "start_fov", 18, 90)
    end_fov = _finite(end_fov if end_fov is not None else (start_fov - 5 if movement in {"dolly_in", "push_pull"} else start_fov),
                       "end_fov", 18, 90)
    focus_distance = _finite(focus_distance, "focus_distance", 0.5, 100)
    cx, cy, cz = _actor_center(choreography)
    spread = max((math.hypot(float((a.get("initial_stage_position") or {}).get("x", 0))-cx,
                             float((a.get("initial_stage_position") or {}).get("z", 0))-cz)
                  for a in actors), default=0)
    base_distance = max(4.5, 6.0 + spread)
    start = (cx + base_distance * 0.45, 3.0, cz + base_distance)
    end = list(start)
    target_start = (cx, 1.15, cz)
    target_end = list(target_start)
    if movement == "dolly_in":
        end = [cx + base_distance * 0.22, 2.55, cz + base_distance * 0.62]
    elif movement == "dolly_out":
        start = (cx + base_distance * 0.22, 2.55, cz + base_distance * 0.62)
        end = [cx + base_distance * 0.55, 3.5, cz + base_distance * 1.35]
    elif movement == "truck_left":
        end[0] -= 3.0
        target_end[0] -= 0.65
    elif movement == "truck_right":
        end[0] += 3.0
        target_end[0] += 0.65
    elif movement == "crane_up":
        end[1] += 2.6
        target_end[1] += 0.35
    elif movement == "crane_down":
        end[1] = max(1.3, end[1] - 1.5)
        target_end[1] -= 0.25
    elif movement == "orbit":
        end = [cx - base_distance * 0.8, 3.1, cz + base_distance * 0.45]
        target_end = [cx, 1.15, cz]
    elif movement == "tracking":
        # Camera follows the centerline; start/end framing includes a modest lead.
        end = [cx - 1.5, 3.0, cz + base_distance * 0.85]
        target_end = [cx + 1.0, 1.15, cz]
    elif movement == "push_pull":
        end = [cx + base_distance * 0.9, 3.0, cz + base_distance * 1.5]
        target_end = [cx, 1.15, cz]
    midpoint = [(start[i] + end[i]) / 2 for i in range(3)]
    target_mid = [(target_start[i] + target_end[i]) / 2 for i in range(3)]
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
        "fps": int(choreography.get("fps", 24)),
        "duration_seconds": scene_duration,
        "focus_distance_metres": focus_distance,
        "focus_mode": "fixed_distance_advisory",
        "keyframes": keyframes,
        "camera_notes": {
            "lens_start_mm_equivalent": round(36 / (2 * math.tan(math.radians(start_fov / 2))), 1),
            "lens_end_mm_equivalent": round(36 / (2 * math.tan(math.radians(end_fov / 2))), 1),
            "movement_description": movement.replace("_", " ").title(),
            "subject_center": [round(cx, 4), round(cy + 1.15, 4), round(cz, 4)],
        },
        "limitations": [
            "This is a deterministic virtual camera blocking path based on initial actor positions, not an AI cinematographer's semantic shot decision.",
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
    if normalized[-1]["time_seconds"] > duration:
        raise CameraDirectorError("Final camera keyframe exceeds path duration.")
    result = dict(data)
    result["duration_seconds"] = duration
    result["keyframes"] = normalized
    return result
