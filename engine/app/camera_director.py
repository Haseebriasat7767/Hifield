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


def evaluate_camera_safety(
    choreography: dict[str, Any], camera_path: dict[str, Any],
    obstacles: list[dict[str, Any]] | None = None,
    aspect_ratio: float = 16 / 9, frame_margin: float = 0.08,
    actor_height: float = 1.8,
) -> dict[str, Any]:
    """Evaluate sampled actor framing and camera-to-subject obstruction.

    Uses a pinhole-camera approximation and spherical obstacle proxies. It is
    deterministic camera-planning QA, not ray-traced visibility or lens physics.
    """
    if not isinstance(choreography, dict) or choreography.get("format") != "hifield_multi_character_choreography_v1":
        raise CameraDirectorError("A valid choreography is required for camera safety evaluation.")
    path = validate_camera_path(camera_path)
    if not 0.5 <= float(aspect_ratio) <= 3.0:
        raise CameraDirectorError("aspect_ratio must be between 0.5 and 3.")
    if not 0.0 <= float(frame_margin) <= 0.3:
        raise CameraDirectorError("frame_margin must be between 0 and 0.3.")
    if not 0.5 <= float(actor_height) <= 3.5:
        raise CameraDirectorError("actor_height must be between 0.5 and 3.5 metres.")
    obstacles = obstacles or []
    if len(obstacles) > 100:
        raise CameraDirectorError("Maximum 100 camera obstruction proxies.")
    normalized_obstacles = []
    for index, item in enumerate(obstacles):
        if not isinstance(item, dict):
            raise CameraDirectorError("Each camera obstruction must be an object.")
        position = item.get("position")
        if not isinstance(position, list) or len(position) != 3:
            raise CameraDirectorError("Obstacle position must be a 3D vector.")
        point = [_finite(v, "obstacle position", -100, 100) for v in position]
        radius = _finite(item.get("radius", 0.5), "obstacle radius", 0.05, 10)
        normalized_obstacles.append({"id": str(item.get("id") or f"obstacle-{index+1}")[:80],
                                     "position": point, "radius": radius})
    checks = []
    warnings = []
    actors = choreography.get("actors") or []
    for keyframe in path["keyframes"]:
        cam = keyframe["position"]
        target = keyframe["target"]
        forward = [target[i] - cam[i] for i in range(3)]
        length = math.sqrt(sum(v*v for v in forward))
        if length < 1e-6:
            raise CameraDirectorError("Camera path contains a zero-length viewing direction.")
        forward = [v/length for v in forward]
        world_up = [0.0, 1.0, 0.0]
        right = [forward[1]*world_up[2]-forward[2]*world_up[1],
                 forward[2]*world_up[0]-forward[0]*world_up[2],
                 forward[0]*world_up[1]-forward[1]*world_up[0]]
        right_len = math.sqrt(sum(v*v for v in right)) or 1.0
        right = [v/right_len for v in right]
        up = [right[1]*forward[2]-right[2]*forward[1],
              right[2]*forward[0]-right[0]*forward[2],
              right[0]*forward[1]-right[1]*forward[0]]
        vfov = math.radians(keyframe["fov"])
        hfov = 2 * math.atan(math.tan(vfov/2) * float(aspect_ratio))
        visible = []
        for actor in actors:
            name = str(actor.get("character_name", "Actor"))
            x, z = _actor_position_at(actor, keyframe["time_seconds"])
            center = [x, actor_height/2, z]
            rel = [center[i]-cam[i] for i in range(3)]
            depth = sum(rel[i]*forward[i] for i in range(3))
            horizontal = sum(rel[i]*right[i] for i in range(3))
            vertical = sum(rel[i]*up[i] for i in range(3))
            if depth <= 0.1:
                visible.append({"actor": name, "inside_frame": False, "depth_metres": round(depth, 3)})
                warnings.append({"code": "actor_behind_camera", "time_seconds": keyframe["time_seconds"], "actor": name})
                continue
            nx = horizontal / (depth * math.tan(hfov/2))
            ny = vertical / (depth * math.tan(vfov/2))
            # Approximate actor silhouette extents in normalized camera coordinates.
            rx = 0.28 / (depth * math.tan(hfov/2))
            ry = (actor_height/2) / (depth * math.tan(vfov/2))
            inside = abs(nx)+rx <= 1-float(frame_margin) and abs(ny)+ry <= 1-float(frame_margin)
            visible.append({"actor": name, "inside_frame": inside, "normalized_center": [round(nx, 3), round(ny, 3)],
                            "depth_metres": round(depth, 3)})
            if not inside:
                warnings.append({"code": "actor_out_of_safe_frame", "time_seconds": keyframe["time_seconds"], "actor": name,
                                 "normalized_center": [round(nx, 3), round(ny, 3)]})
        blocked = []
        segment = [target[i]-cam[i] for i in range(3)]
        seg_len2 = sum(v*v for v in segment) or 1.0
        for obstacle in normalized_obstacles:
            rel = [obstacle["position"][i]-cam[i] for i in range(3)]
            t = max(0.0, min(1.0, sum(rel[i]*segment[i] for i in range(3))/seg_len2))
            closest = [cam[i]+t*segment[i] for i in range(3)]
            distance = math.dist(closest, obstacle["position"])
            if 0.0 < t < 0.98 and distance < obstacle["radius"]:
                blocked.append(obstacle["id"])
                warnings.append({"code": "camera_sightline_obstructed", "time_seconds": keyframe["time_seconds"],
                                 "obstacle_id": obstacle["id"], "clearance_metres": round(distance-obstacle["radius"], 3)})
        checks.append({"time_seconds": keyframe["time_seconds"], "actors": visible,
                       "obstructed_by": blocked, "camera_position": cam, "look_target": target})
    return {"format": "hifield_camera_safety_v1", "path_id": path.get("path_id"),
            "sample_count": len(checks), "checks": checks, "warnings": warnings,
            "summary": {"warning_count": len(warnings),
                        "out_of_frame_count": sum(w["code"] == "actor_out_of_safe_frame" for w in warnings),
                        "obstruction_count": sum(w["code"] == "camera_sightline_obstructed" for w in warnings)},
            "requires_human_review": True,
            "limitations": ["Framing uses actor center/height proxies and a pinhole camera; it does not inspect actual meshes, lens distortion or motion blur.",
                            "Obstruction tests use supplied spherical proxies and a single center sightline, not scene-graph ray tracing.",
                            "No camera path is automatically changed by this diagnostic; adjust and re-evaluate before production."]}


def build_safe_camera_path(
    choreography: dict[str, Any], movement: str = "tracking",
    duration_seconds: float | None = None, start_fov: float = 42,
    end_fov: float | None = None, focus_distance: float = 6.0,
    aspect_ratio: float = 16 / 9, frame_margin: float = 0.08,
) -> dict[str, Any]:
    """Build a conservative wider framing path and attach a safety report."""
    path = build_camera_path(choreography, movement, duration_seconds, start_fov,
                             end_fov, focus_distance)
    # Iteratively widen the camera by moving it away from each look target while
    # preserving its direction and authored timing.
    for _ in range(8):
        safety = evaluate_camera_safety(choreography, path, aspect_ratio=aspect_ratio,
                                        frame_margin=frame_margin)
        if safety["summary"]["out_of_frame_count"] == 0:
            path["safety_report"] = safety
            path["safety_adjustments"] = _ + 0
            path["limitations"] = [item for item in path.get("limitations", []) if "collision avoidance" not in item]
            path["limitations"].append("Automated safe framing uses actor bounding proxies; it does not avoid physical obstacles or guarantee mesh-level composition.")
            return path
        for frame in path["keyframes"]:
            direction = [frame["position"][i]-frame["target"][i] for i in range(3)]
            distance = math.sqrt(sum(v*v for v in direction)) or 1.0
            scale = 1.18
            frame["position"] = [round(frame["target"][i]+direction[i]*scale, 4) for i in range(3)]
            frame["fov"] = max(18.0, min(90.0, frame["fov"] + 1.5))
    path["safety_report"] = evaluate_camera_safety(choreography, path, aspect_ratio=aspect_ratio,
                                                    frame_margin=frame_margin)
    path["safety_adjustments"] = 8
    return path
