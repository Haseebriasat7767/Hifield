"""Rig-aware, portable actor animation export package builder.

The package preserves source channels, adds authored reactive cues as bounded
procedural channels, and records explicit rig mappings for downstream import.
"""
from __future__ import annotations
import copy, math
from typing import Any

FORMAT = "hifield_actor_animation_v1"
DEFAULT_BONE_ALIASES = {
    "head_pitch": ["head", "Head", "mixamorig:Head"],
    "head_yaw": ["head", "Head", "mixamorig:Head"],
    "spine_pitch": ["spine", "Spine", "mixamorig:Spine"],
    "spine_sway": ["spine", "Spine", "mixamorig:Spine"],
    "pelvis_sway": ["pelvis", "Hips", "mixamorig:Hips"],
    "hip_shift": ["pelvis", "Hips", "mixamorig:Hips"],
    "clavicle_lift.L": ["clavicle.L", "LeftShoulder", "mixamorig:LeftShoulder"],
    "clavicle_lift.R": ["clavicle.R", "RightShoulder", "mixamorig:RightShoulder"],
    "upper_arm_swing.L": ["upper_arm.L", "LeftArm", "mixamorig:LeftArm"],
    "upper_arm_swing.R": ["upper_arm.R", "RightArm", "mixamorig:RightArm"],
    "elbow_bend.L": ["forearm.L", "LeftForeArm", "mixamorig:LeftForeArm"],
    "elbow_bend.R": ["forearm.R", "RightForeArm", "mixamorig:RightForeArm"],
    "wrist_turn.L": ["hand.L", "LeftHand", "mixamorig:LeftHand"],
    "wrist_turn.R": ["hand.R", "RightHand", "mixamorig:RightHand"],
}
GESTURES = {
    "open": {"upper_arm_swing.L": .12, "upper_arm_swing.R": -.12},
    "restrained": {"upper_arm_swing.L": -.045, "upper_arm_swing.R": .045},
    "defensive": {"elbow_bend.L": .12, "elbow_bend.R": .12},
    "point": {"upper_arm_swing.R": -.18, "elbow_bend.R": -.08},
    "reach": {"upper_arm_swing.R": -.14, "elbow_bend.R": -.04},
    "withdraw": {"spine_pitch": .035, "upper_arm_swing.L": -.045, "upper_arm_swing.R": .045},
    "grounded": {},
}
EMOTIONS = {
    "happy": {"spine_pitch": -.012, "clavicle_lift.L": .018, "clavicle_lift.R": .018},
    "sad": {"spine_pitch": .035, "head_pitch": .025},
    "angry": {"spine_pitch": -.028, "elbow_bend.L": .045, "elbow_bend.R": .045},
    "fearful": {"spine_pitch": .028, "elbow_bend.L": .065, "elbow_bend.R": .065},
    "surprised": {"spine_pitch": -.018, "head_pitch": -.025},
    "disgusted": {"spine_pitch": .018, "head_pitch": .018},
    "contempt": {"spine_pitch": -.008, "head_yaw": .018},
}

class ActorAnimationError(ValueError):
    pass

def _finite(value, label):
    try: result = float(value)
    except (TypeError, ValueError): raise ActorAnimationError(f"{label} must be numeric.") from None
    if not math.isfinite(result): raise ActorAnimationError(f"{label} must be finite.")
    return result

def build_actor_animation_package(reactive_report: dict, actor_tracks: dict[str, dict],
                                  rig_profiles: dict[str, dict] | None = None) -> dict:
    if not isinstance(reactive_report, dict) or reactive_report.get("format") != "hifield_reactive_choreography_v1":
        raise ActorAnimationError("A valid reactive choreography report is required.")
    if not isinstance(actor_tracks, dict) or not actor_tracks or len(actor_tracks) > 4:
        raise ActorAnimationError("Provide 1–4 actor performance tracks.")
    fps = int(reactive_report.get("fps", 24))
    if not 1 <= fps <= 120: raise ActorAnimationError("FPS must be between 1 and 120.")
    duration = _finite(reactive_report.get("duration_seconds", 0), "duration_seconds")
    if not 0 <= duration <= 86400: raise ActorAnimationError("Duration is outside the supported range.")
    profiles = rig_profiles or {}
    directives = reactive_report.get("directives") or []
    actors = []
    for name, source in actor_tracks.items():
        if not isinstance(name, str) or not name.strip() or not isinstance(source, dict):
            raise ActorAnimationError("Actor names and performance tracks must be valid.")
        body = source.get("body_track") or {}
        facial = source.get("facial_track") or {}
        frames = body.get("keyframes") or []
        if len(frames) > 36001: raise ActorAnimationError("Maximum 36001 body keyframes per actor.")
        facial_frames = facial.get("keyframes") or []
        profile = profiles.get(name) or {}
        aliases = copy.deepcopy(DEFAULT_BONE_ALIASES)
        custom = profile.get("bone_aliases") or {}
        if not isinstance(custom, dict) or len(custom) > 80: raise ActorAnimationError("Invalid bone alias map.")
        for channel, names in custom.items():
            if not isinstance(names, list) or len(names) > 12 or not all(isinstance(v, str) and v for v in names):
                raise ActorAnimationError(f"Invalid aliases for {channel}.")
            aliases[channel] = list(names)
        morph_aliases = profile.get("morph_aliases") or {}
        if not isinstance(morph_aliases, dict) or len(morph_aliases) > 80: raise ActorAnimationError("Invalid morph alias map.")
        body_by_frame = {}
        for i, frame in enumerate(frames):
            t = _finite(frame.get("time_seconds", i / fps), "body frame time")
            channels = frame.get("body_channels") or frame.get("channels") or {}
            body_by_frame[round(t * fps)] = {"frame": round(t * fps), "time_seconds": round(t, 4),
                                             "body_channels": copy.deepcopy(channels), "facial_channels": {}}
        for i, frame in enumerate(facial_frames):
            t = _finite(frame.get("time_seconds", frame.get("frame", i) / fps), "facial frame time")
            index = round(t * fps)
            target = body_by_frame.setdefault(index, {"frame": index, "time_seconds": round(t, 4),
                                                       "body_channels": {}, "facial_channels": {}})
            target["facial_channels"].update(copy.deepcopy(frame.get("channels") or frame.get("facial_channels") or {}))
        actor_directives = [d for d in directives if str(d.get("actor", "")).casefold() == name.casefold()]
        event_annotations = []
        for directive in actor_directives:
            start = _finite(directive.get("time_seconds", 0), "directive time")
            end = start + _finite(directive.get("duration_seconds", 0), "directive duration")
            if start < 0 or end > duration + 0.001: continue
            intensity = max(0.0, min(1.0, _finite(directive.get("intensity", .5), "directive intensity")))
            gesture = GESTURES.get(directive.get("gesture"), {})
            emotion = EMOTIONS.get(directive.get("emotion"), {})
            event_annotations.append({k: directive.get(k) for k in ("type", "source", "attention_target", "emotion", "gesture", "posture")})
            event_annotations[-1].update({"start_seconds": round(start, 4), "end_seconds": round(end, 4),
                                          "intensity": intensity, "requires_human_review": True})
            first, last = max(0, round(start * fps)), min(round(duration * fps), round(end * fps))
            for frame_no in range(first, last + 1):
                t = frame_no / fps
                edge = min(1.0, (t-start)/min(.2, (end-start)/2), (end-t)/min(.2, (end-start)/2))
                gain = max(0.0, edge) * intensity
                if gain <= 0: continue
                target = body_by_frame.setdefault(frame_no, {"frame": frame_no, "time_seconds": round(t, 4),
                                                               "body_channels": {}, "facial_channels": {}})
                for channel, value in {**gesture, **emotion}.items():
                    target["body_channels"][channel] = max(-1.0, min(1.0,
                        float(target["body_channels"].get(channel, 0)) + value * gain))
        for item in body_by_frame.values():
            for channel, value in list(item["body_channels"].items()):
                number = _finite(value, channel)
                item["body_channels"][channel] = round(max(-1.0, min(1.0, number)), 5)
            for channel, value in list(item["facial_channels"].items()):
                number = _finite(value, channel)
                item["facial_channels"][channel] = round(max(0.0, min(1.0, number)), 5)
        keyframes = sorted(body_by_frame.values(), key=lambda f: f["frame"])
        actors.append({"character_name": name, "rig_profile": profile.get("name", "custom" if custom else "Hifield humanoid"),
                       "bone_aliases": aliases, "morph_aliases": morph_aliases,
                       "keyframes": keyframes, "events": event_annotations,
                       "summary": {"keyframe_count": len(keyframes), "body_channels": sorted({k for f in keyframes for k in f["body_channels"]}),
                                   "facial_channels": sorted({k for f in keyframes for k in f["facial_channels"]}),
                                   "event_count": len(event_annotations)}})
    return {"format": FORMAT, "project_id": reactive_report.get("project_id"),
            "source_reactive_id": reactive_report.get("reactive_id"), "fps": fps,
            "duration_seconds": duration, "actors": actors, "actor_count": len(actors),
            "requires_human_rig_review": True,
            "limitations": ["Procedural authored cues are not motion capture or learned acting.",
                            "Bone aliases are suggestions; validate axes, rest pose and joint limits on each GLB.",
                            "Facial channels require compatible morph targets; missing controls are reported by the importer.",
                            "No IK, foot locking, balance, collision or physical contact solving is included."]}
