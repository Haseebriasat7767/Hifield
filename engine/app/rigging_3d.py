"""Procedural humanoid 3D rig manifest generator.

This creates a deterministic skeleton specification suitable for Blender
armature construction. It does not infer depth from 2D footage or skin a mesh.
"""
from __future__ import annotations

from typing import Any
import re

RIG_VERSION = "hifield_humanoid_rig_v1"

# Coordinates are in metres in a right-handed Y-up character space.
# X is character left/right, Y is up, Z is forward.
DEFAULT_DIMENSIONS = {
    "height": 1.78,
    "shoulder_width": 0.42,
    "hip_width": 0.30,
    "torso_length": 0.54,
    "upper_arm": 0.30,
    "forearm": 0.27,
    "thigh": 0.43,
    "shin": 0.43,
    "neck": 0.12,
    "head": 0.23,
    "foot": 0.24,
}


def _safe_project_id(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", value or ""):
        raise ValueError("Invalid project id.")
    return value


def create_humanoid_rig_manifest(
    project_id: str,
    character_name: str = "Hifield Character",
    dimensions: dict[str, float] | None = None,
    source_animation_id: str | None = None,
) -> dict[str, Any]:
    """Build a symmetric humanoid rest-pose rig with mapped joint constraints."""
    project_id = _safe_project_id(project_id)
    dims = dict(DEFAULT_DIMENSIONS)
    for key, raw in (dimensions or {}).items():
        if key not in dims:
            raise ValueError(f"Unsupported rig dimension: {key}")
        value = float(raw)
        if not 0.03 <= value <= 3.0:
            raise ValueError(f"{key} must be between 0.03 and 3 metres.")
        dims[key] = value

    # Scale vertical segments proportionally to the requested character height.
    base_height = sum((0.43, 0.43, 0.54, 0.12, 0.23))
    scale = dims["height"] / base_height
    thigh = dims["thigh"] * scale
    shin = dims["shin"] * scale
    torso = dims["torso_length"] * scale
    neck = dims["neck"] * scale
    head = dims["head"] * scale
    shoulder_y = thigh + shin + torso
    hip_y = thigh + shin
    shoulder_x = dims["shoulder_width"] / 2
    hip_x = dims["hip_width"] / 2
    arm_u = dims["upper_arm"]
    arm_f = dims["forearm"]
    foot = dims["foot"]
    joints = {
        "pelvis": [0, hip_y, 0], "spine": [0, hip_y + torso * 0.52, 0],
        "chest": [0, shoulder_y, 0], "neck": [0, shoulder_y + neck * 0.55, 0],
        "head": [0, shoulder_y + neck + head * 0.5, 0],
        "shoulder.L": [shoulder_x, shoulder_y, 0], "elbow.L": [shoulder_x + arm_u, shoulder_y - 0.03, 0],
        "wrist.L": [shoulder_x + arm_u + arm_f, shoulder_y - 0.05, 0], "hand.L": [shoulder_x + arm_u + arm_f + 0.09, shoulder_y - 0.05, 0],
        "shoulder.R": [-shoulder_x, shoulder_y, 0], "elbow.R": [-shoulder_x - arm_u, shoulder_y - 0.03, 0],
        "wrist.R": [-shoulder_x - arm_u - arm_f, shoulder_y - 0.05, 0], "hand.R": [-shoulder_x - arm_u - arm_f - 0.09, shoulder_y - 0.05, 0],
        "hip.L": [hip_x, hip_y, 0], "knee.L": [hip_x, shin, 0], "ankle.L": [hip_x, 0.10, 0], "foot.L": [hip_x, 0.07, foot * 0.45],
        "hip.R": [-hip_x, hip_y, 0], "knee.R": [-hip_x, shin, 0], "ankle.R": [-hip_x, 0.10, 0], "foot.R": [-hip_x, 0.07, foot * 0.45],
    }
    bones = [
        ("root", None, "pelvis", None, "root"),
        ("pelvis", "pelvis", "spine", "root", "hips"),
        ("spine", "spine", "chest", "pelvis", "spine"),
        ("neck", "chest", "neck", "spine", "neck"),
        ("head", "neck", "head", "neck", "head"),
    ]
    for side in ("L", "R"):
        bones.extend([
            (f"clavicle.{side}", "chest", f"shoulder.{side}", "spine", "clavicle"),
            (f"upper_arm.{side}", f"shoulder.{side}", f"elbow.{side}", f"clavicle.{side}", "shoulder"),
            (f"forearm.{side}", f"elbow.{side}", f"wrist.{side}", f"upper_arm.{side}", "elbow"),
            (f"hand.{side}", f"wrist.{side}", f"hand.{side}", f"forearm.{side}", "hand"),
            (f"hip.{side}", "pelvis", f"hip.{side}", "pelvis", "hip"),
            (f"thigh.{side}", f"hip.{side}", f"knee.{side}", f"hip.{side}", "thigh"),
            (f"shin.{side}", f"knee.{side}", f"ankle.{side}", f"thigh.{side}", "knee"),
            (f"foot.{side}", f"ankle.{side}", f"foot.{side}", f"shin.{side}", "foot"),
        ])
    rig_bones = []
    for bone_name, head_joint, tail_joint, parent, kind in bones:
        head_pos = joints.get(head_joint, [0, 0, 0]) if head_joint else [0, 0, 0]
        tail_pos = joints.get(tail_joint, [0, 0.08, 0])
        rig_bones.append({
            "name": bone_name, "head": head_pos, "tail": tail_pos,
            "parent": parent, "kind": kind,
            "deform": kind not in ("root", "clavicle"),
            "limits_degrees": {
                "hip": {"x": [-120, 45], "y": [-45, 45], "z": [-35, 35]},
                "knee": {"x": [-5, 150], "y": [-10, 10], "z": [-10, 10]},
                "shoulder": {"x": [-100, 100], "y": [-90, 90], "z": [-120, 120]},
                "elbow": {"x": [0, 150], "y": [-10, 10], "z": [-10, 10]},
            }.get(kind, {"x": [-180, 180], "y": [-180, 180], "z": [-180, 180]}),
        })

    # COCO-17 to semantic rig joint map for later animation retarget adapters.
    source_map = {
        "left_shoulder": "shoulder.L", "right_shoulder": "shoulder.R",
        "left_elbow": "elbow.L", "right_elbow": "elbow.R",
        "left_wrist": "wrist.L", "right_wrist": "wrist.R",
        "left_hip": "hip.L", "right_hip": "hip.R",
        "left_knee": "knee.L", "right_knee": "knee.R",
        "left_ankle": "ankle.L", "right_ankle": "ankle.R",
        "nose": "head",
    }
    return {
        "format": RIG_VERSION, "project_id": project_id,
        "character_name": str(character_name or "Hifield Character")[:120],
        "coordinate_system": {"handedness": "right", "up_axis": "Y", "forward_axis": "Z", "units": "metres"},
        "rest_pose": "A-pose approximation; arm segments extend laterally",
        "dimensions_metres": dims, "joints": joints, "bones": rig_bones,
        "source_joint_map": source_map, "source_animation_id": source_animation_id,
        "bone_count": len(rig_bones),
        "limitations": [
            "This is a procedural skeleton manifest, not a character mesh or skinning solution.",
            "2D pose tracks do not contain depth; Z coordinates are a neutral rest-pose assumption.",
            "Joint limits are starter constraints and should be tuned for the character and target rig.",
            "Facial controls, fingers, twist bones, IK solvers and production retarget calibration are not included.",
        ],
    }
