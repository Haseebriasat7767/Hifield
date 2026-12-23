"""Constraint-based multi-character interaction planner.

Produces deterministic stage-space collision corrections, two-bone reach targets,
and planted-foot constraints. It is a planning/preview solver, not a physics engine
or a production-grade rig-space IK implementation.
"""
from __future__ import annotations

import math
import uuid
from typing import Any


class InteractionEngineError(ValueError):
    """Invalid interaction solve request."""


def _vec3(value: Any, label: str) -> list[float]:
    if not isinstance(value, (list, tuple)) or len(value) != 3:
        raise InteractionEngineError(f"{label} must be a three-number [x, y, z] vector.")
    try:
        result = [float(v) for v in value]
    except (TypeError, ValueError) as exc:
        raise InteractionEngineError(f"{label} must contain numeric values.") from exc
    if not all(math.isfinite(v) and abs(v) <= 20 for v in result):
        raise InteractionEngineError(f"{label} values must be finite and within ±20 metres.")
    return result


def _normalize(v: list[float], fallback: list[float] | None = None) -> list[float]:
    length = math.sqrt(sum(x * x for x in v))
    if length < 1e-8:
        return list(fallback or [1.0, 0.0, 0.0])
    return [x / length for x in v]


def _cross(a: list[float], b: list[float]) -> list[float]:
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def solve_two_bone_reach(
    shoulder: list[float], target: list[float], upper_length: float = 0.32,
    forearm_length: float = 0.28, pole: list[float] | None = None,
) -> dict[str, Any]:
    """Return a stable analytic elbow/wrist target in world space."""
    direction = [target[i] - shoulder[i] for i in range(3)]
    distance = math.sqrt(sum(v * v for v in direction))
    axis = _normalize(direction, [0.0, 0.0, 1.0])
    minimum = abs(upper_length - forearm_length) + 1e-4
    maximum = upper_length + forearm_length - 1e-4
    clamped = max(minimum, min(maximum, distance))
    pole_vector = pole or [0.0, 0.0, 1.0]
    bend = _normalize(_cross(axis, pole_vector), [0.0, 1.0, 0.0])
    # Recompute if the preferred pole is parallel to the reach direction.
    if abs(sum(bend[i] * bend[i] for i in range(3)) - 1.0) > 1e-5:
        bend = _normalize(_cross(axis, [0.0, 1.0, 0.0]), [0.0, 0.0, 1.0])
    cosine = max(-1.0, min(1.0, (upper_length**2 + clamped**2 - forearm_length**2) / (2 * upper_length * clamped)))
    along = upper_length * cosine
    side = upper_length * math.sqrt(max(0.0, 1.0 - cosine**2))
    elbow = [shoulder[i] + axis[i] * along + bend[i] * side for i in range(3)]
    wrist = [shoulder[i] + axis[i] * clamped for i in range(3)]
    return {
        "shoulder": [round(v, 4) for v in shoulder],
        "elbow": [round(v, 4) for v in elbow],
        "wrist": [round(v, 4) for v in wrist],
        "target": [round(v, 4) for v in target],
        "reach_residual_metres": round(max(0.0, distance - maximum), 4),
        "reachable": distance <= maximum + 1e-4 and distance >= minimum - 1e-4,
    }


def solve_interactions(
    choreography: dict[str, Any], props: list[dict[str, Any]] | None = None,
    events: list[dict[str, Any]] | None = None, minimum_actor_separation: float = 0.85,
) -> dict[str, Any]:
    if not isinstance(choreography, dict) or choreography.get("format") != "hifield_multi_character_choreography_v1":
        raise InteractionEngineError("Provide a Hifield multi-character choreography document.")
    actors = choreography.get("actors")
    if not isinstance(actors, list) or not 2 <= len(actors) <= 4:
        raise InteractionEngineError("Interaction solving supports 2–4 actors.")
    props = props or []
    events = events or []
    if len(props) > 40 or len(events) > 100:
        raise InteractionEngineError("Maximum 40 props and 100 interaction events.")
    fps = int(choreography.get("fps", 24))
    if fps not in (12, 24, 30):
        raise InteractionEngineError("FPS must be 12, 24 or 30.")
    if not math.isfinite(float(minimum_actor_separation)) or not 0.4 <= float(minimum_actor_separation) <= 3.0:
        raise InteractionEngineError("Minimum actor separation must be between 0.4 and 3 metres.")

    actor_names = [str(a.get("character_name", "")).strip() for a in actors]
    if any(not n for n in actor_names) or len({n.casefold() for n in actor_names}) != len(actor_names):
        raise InteractionEngineError("Choreography actor names must be unique and non-empty.")
    prop_by_id: dict[str, dict[str, Any]] = {}
    normalized_props = []
    for index, raw in enumerate(props):
        if not isinstance(raw, dict):
            raise InteractionEngineError("Each prop must be an object.")
        prop_id = str(raw.get("id") or f"prop-{index+1}")[:80]
        if prop_id in prop_by_id:
            raise InteractionEngineError("Prop IDs must be unique.")
        position = _vec3(raw.get("position"), f"Prop {prop_id} position")
        radius = float(raw.get("radius", 0.18))
        if not math.isfinite(radius) or not 0.03 <= radius <= 2.0:
            raise InteractionEngineError("Prop radius must be between 0.03 and 2 metres.")
        item = {"id": prop_id, "name": str(raw.get("name") or prop_id)[:100],
                "position": position, "radius": radius}
        prop_by_id[prop_id] = item
        normalized_props.append(item)

    normalized_events = []
    for raw in events:
        if not isinstance(raw, dict):
            raise InteractionEngineError("Each interaction event must be an object.")
        kind = str(raw.get("type", ""))
        actor = str(raw.get("actor", ""))
        if actor.casefold() not in {n.casefold() for n in actor_names}:
            raise InteractionEngineError(f"Unknown interaction actor: {actor}")
        start, end = float(raw.get("start_seconds", 0)), float(raw.get("end_seconds", 1))
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start or end > 600:
            raise InteractionEngineError("Interaction event times must satisfy 0 ≤ start < end ≤ 600.")
        if kind == "hand_contact":
            hand = str(raw.get("hand", "right")).lower()
            if hand not in ("left", "right"):
                raise InteractionEngineError("Hand contact must use left or right.")
            if raw.get("prop_id"):
                prop_id = str(raw["prop_id"])
                if prop_id not in prop_by_id:
                    raise InteractionEngineError(f"Unknown prop ID: {prop_id}")
                target = prop_by_id[prop_id]["position"]
                target_kind = "prop"
            else:
                target = _vec3(raw.get("target_position"), "Hand contact target")
                target_kind = "point"
            normalized_events.append({"type": kind, "actor": actor, "hand": hand,
                                       "start_seconds": start, "end_seconds": end,
                                       "target_position": target, "target_kind": target_kind,
                                       "prop_id": raw.get("prop_id")})
        elif kind == "foot_lock":
            side = str(raw.get("foot", "left")).lower()
            if side not in ("left", "right"):
                raise InteractionEngineError("Foot lock must use left or right.")
            normalized_events.append({"type": kind, "actor": actor, "foot": side,
                                       "start_seconds": start, "end_seconds": end})
        elif kind == "actor_avoidance":
            other = str(raw.get("other_actor", ""))
            if other.casefold() not in {n.casefold() for n in actor_names} or other.casefold() == actor.casefold():
                raise InteractionEngineError("Actor avoidance requires a different known other_actor.")
            normalized_events.append({"type": kind, "actor": actor, "other_actor": other,
                                       "start_seconds": start, "end_seconds": end})
        else:
            raise InteractionEngineError(f"Unsupported interaction type: {kind}")

    duration = float(choreography.get("duration_seconds", 0))
    if not math.isfinite(duration) or not 0 < duration <= 600:
        raise InteractionEngineError("Choreography duration must be between 0 and 600 seconds.")
    frame_total = sum(len(a.get("keyframes") or []) for a in actors)
    if frame_total > 5000:
        raise InteractionEngineError("Choreography exceeds the 5,000-keyframe interaction limit.")

    tracks: dict[str, list[dict[str, Any]]] = {}
    warnings: list[dict[str, Any]] = []
    for actor in actors:
        name = str(actor["character_name"])
        frames = actor.get("keyframes") or []
        if not frames:
            raise InteractionEngineError(f"Actor {name} has no keyframes.")
        copied = []
        for frame in frames:
            item = dict(frame)
            pos = item.get("stage_position") or actor.get("initial_stage_position") or {"x": 0, "z": 0}
            item["_pos"] = [float(pos.get("x", 0)), 0.0, float(pos.get("z", 0))]
            copied.append(item)
        tracks[name.casefold()] = copied

    # Solve all source keyframes in chronological order. Collision correction is symmetric.
    times = sorted({round(float(f.get("time_seconds", 0)), 4) for track in tracks.values() for f in track})
    if len(times) * len(actors) > 5000:
        raise InteractionEngineError("Synchronized interaction solve exceeds 5,000 output keyframes.")
    output_tracks = []
    for actor_index, actor in enumerate(actors):
        name = str(actor["character_name"])
        frames = tracks[name.casefold()]
        solved_frames = []
        foot_anchors: dict[str, list[float]] = {}
        for time in times:
            source = min(frames, key=lambda f: abs(float(f.get("time_seconds", 0)) - time))
            position = list(source["_pos"])
            active = [e for e in normalized_events if e["actor"].casefold() == name.casefold()
                      and e["start_seconds"] <= time <= e["end_seconds"]]
            # Plant the selected foot in world space by cancelling root drift.
            for event in active:
                if event["type"] == "foot_lock":
                    foot = event["foot"]
                    offset = [-0.12 if foot == "left" else 0.12, 0.0, 0.12]
                    if foot not in foot_anchors:
                        foot_anchors[foot] = [position[i] + offset[i] for i in range(3)]
                    anchor = foot_anchors[foot]
                    position = [anchor[i] - offset[i] for i in range(3)]
            solved_frames.append({
                "frame": source.get("frame", len(solved_frames)),
                "time_seconds": time,
                "stage_position": {"x": round(position[0], 4), "z": round(position[2], 4)},
                "facing_degrees": source.get("facing_degrees", 0),
                "interaction_joints": {},
                "foot_contacts": {},
                "collision_adjustment": [0.0, 0.0, 0.0],
            })
        output_tracks.append({"character_name": name, "initial_stage_position": actor.get("initial_stage_position", {"x": 0, "z": 0}),
                              "keyframes": solved_frames})

    # Apply a deterministic, symmetric separation correction at every synchronized time.
    collision_count = 0
    for frame_index, time in enumerate(times):
        for i in range(len(output_tracks)):
            for j in range(i + 1, len(output_tracks)):
                a, b = output_tracks[i]["keyframes"][frame_index], output_tracks[j]["keyframes"][frame_index]
                pa, pb = a["stage_position"], b["stage_position"]
                dx, dz = pa["x"] - pb["x"], pa["z"] - pb["z"]
                distance = math.hypot(dx, dz)
                if distance >= minimum_actor_separation:
                    continue
                collision_count += 1
                direction = _normalize([dx, 0.0, dz], [-1.0 if i < j else 1.0, 0.0, 0.0])
                a_name, b_name = output_tracks[i]["character_name"], output_tracks[j]["character_name"]
                a_locked = any(e["type"] == "foot_lock" and e["actor"].casefold() == a_name.casefold()
                               and e["start_seconds"] <= time <= e["end_seconds"] for e in normalized_events)
                b_locked = any(e["type"] == "foot_lock" and e["actor"].casefold() == b_name.casefold()
                               and e["start_seconds"] <= time <= e["end_seconds"] for e in normalized_events)
                if a_locked and b_locked:
                    push_a = push_b = 0.0
                elif a_locked:
                    push_a, push_b = 0.0, minimum_actor_separation - distance
                elif b_locked:
                    push_a, push_b = minimum_actor_separation - distance, 0.0
                else:
                    push_a = push_b = (minimum_actor_separation - distance) / 2.0
                for frame, sign, push in ((a, 1.0, push_a), (b, -1.0, push_b)):
                    nx = max(-10.0, min(10.0, frame["stage_position"]["x"] + direction[0] * push * sign))
                    nz = max(-10.0, min(10.0, frame["stage_position"]["z"] + direction[2] * push * sign))
                    frame["collision_adjustment"][0] += nx - frame["stage_position"]["x"]
                    frame["collision_adjustment"][2] += nz - frame["stage_position"]["z"]
                    frame["stage_position"] = {"x": round(nx, 4), "z": round(nz, 4)}
                new_distance = math.hypot(a["stage_position"]["x"] - b["stage_position"]["x"],
                                          a["stage_position"]["z"] - b["stage_position"]["z"])
                if new_distance + 1e-3 < minimum_actor_separation:
                    warnings.append({"code": "actor_collision_unresolved", "time_seconds": time,
                                     "actors": [output_tracks[i]["character_name"], output_tracks[j]["character_name"]],
                                     "remaining_separation_metres": round(new_distance, 4)})

    reach_count = 0
    for track in output_tracks:
        name = track["character_name"]
        for frame in track["keyframes"]:
            time = frame["time_seconds"]
            active = [e for e in normalized_events if e["actor"].casefold() == name.casefold()
                      and e["start_seconds"] <= time <= e["end_seconds"]]
            root = frame["stage_position"]
            for event in active:
                if event["type"] == "hand_contact":
                    side = event["hand"]
                    shoulder = [root["x"] + (-0.22 if side == "left" else 0.22), 1.45, root["z"]]
                    reach = solve_two_bone_reach(shoulder, event["target_position"])
                    frame["interaction_joints"][side + "_arm"] = reach
                    residual = float(reach["reach_residual_metres"])
                    locked_feet = sorted({e["foot"] for e in active if e["type"] == "foot_lock"})
                    target_dx = float(event["target_position"][0]) - float(root["x"])
                    target_dz = float(event["target_position"][2]) - float(root["z"])
                    target_len = math.hypot(target_dx, target_dz) or 1.0
                    shift = min(0.12, residual * 0.25)
                    frame["balance"] = {
                        "status": "reach_limited" if residual > 0.02 else "stable_reach",
                        "support_feet": locked_feet,
                        "recommended_root_shift": [round(target_dx / target_len * shift, 4), 0.0,
                                                   round(target_dz / target_len * shift, 4)],
                        "root_shift_applied": False,
                        "reach_residual_metres": round(residual, 4),
                        "requires_human_review": True,
                    }
                    if residual > 0.02:
                        warnings.append({"code": "hand_reach_exceeds_arm_length", "actor": name,
                                         "time_seconds": time, "hand": side,
                                         "residual_metres": round(residual, 4),
                                         "detail": "The hand target exceeds the analytic arm reach. Review the target or adjust blocking; the suggested pelvis shift is advisory."})
                    reach_count += 1
                elif event["type"] == "foot_lock":
                    side = event["foot"]
                    frame["foot_contacts"][side] = {
                        "locked": True,
                        "position": [round(root["x"] + (-0.12 if side == "left" else 0.12), 4), 0.0,
                                     round(root["z"] + 0.12, 4)],
                    }

    return {
        "format": "hifield_interaction_solve_v1",
        "solve_id": uuid.uuid4().hex,
        "project_id": choreography.get("project_id"),
        "fps": fps,
        "duration_seconds": duration,
        "actors": output_tracks,
        "props": normalized_props,
        "events": normalized_events,
        "diagnostics": {
            "source_keyframes": frame_total,
            "output_keyframes": sum(len(a["keyframes"]) for a in output_tracks),
            "collision_corrections": collision_count,
            "hand_reach_solves": reach_count,
            "unresolved_warnings": len(warnings),
            "balance_warnings": sum(w["code"] == "hand_reach_exceeds_arm_length" for w in warnings),
            "warnings": warnings,
        },
        "limitations": [
            "Actor avoidance uses a simplified 2D stage-footprint separation rule; it is not a full-body collision or physics simulation.",
            "Hand contact returns analytic world-space shoulder/elbow/wrist targets; provider-specific rig-space bone rotations and IK are not yet applied to the character mesh.",
            "Foot locks constrain stage-space foot anchors by adjusting actor root positions; they do not solve ankle orientation, ground slope or balance.",
            "Props are static contact targets; grasping, hand-object attachment, mass, dynamics and release physics are not simulated.",
            "Human review is required before using solved blocking in final footage.",
        ],
    }
