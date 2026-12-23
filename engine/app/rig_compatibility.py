"""GLB humanoid skeleton inspection and Hifield choreography retarget planning.

This is a structural compatibility check and name-based animation adapter. It
does not measure skin deformation, solve IK, or guarantee a production rig.
"""
from __future__ import annotations

import json
import re
import struct
from typing import Any
from .facial_rig_calibration import calibrate_facial_rig


class RigCompatibilityError(ValueError):
    pass


def _read_glb_json(data: bytes) -> dict[str, Any]:
    if not isinstance(data, (bytes, bytearray)) or len(data) < 20 or data[:4] != b"glTF":
        raise RigCompatibilityError("Asset is not a valid binary GLB.")
    magic, version, total_length = struct.unpack_from("<4sII", data, 0)
    if magic != b"glTF" or version != 2 or total_length > len(data) or total_length < 20:
        raise RigCompatibilityError("Unsupported or truncated GLB container.")
    offset = 12
    while offset + 8 <= total_length:
        chunk_length, chunk_type = struct.unpack_from("<II", data, offset)
        offset += 8
        end = offset + chunk_length
        if end > total_length:
            raise RigCompatibilityError("GLB contains a truncated chunk.")
        if chunk_type == 0x4E4F534A:
            try:
                return json.loads(data[offset:end].decode("utf-8").rstrip(" \t\r\n\0"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise RigCompatibilityError("GLB JSON chunk is invalid.") from exc
        offset = end
    raise RigCompatibilityError("GLB has no JSON scene chunk.")


def _normalize_bone_name(value: str) -> str:
    name = str(value or "").strip().lower()
    name = re.sub(r"^(mixamorig|armature|bip001|bip01)[_: -]*", "", name)
    return re.sub(r"[^a-z0-9]", "", name)


# Ordered aliases; first match wins when a provider skeleton has multiple spine bones.
ALIASES = {
    "root": ("root", "armature"),
    "pelvis": ("hips", "pelvis", "hip"),
    "spine": ("spine", "spine0", "spine01"),
    "chest": ("spine2", "spine02", "chest", "upperchest", "spine1", "spine01"),
    "neck": ("neck",),
    "head": ("head",),
    "clavicle.L": ("leftshoulder", "shoulderl", "leftclavicle", "claviclel"),
    "clavicle.R": ("rightshoulder", "shoulderr", "rightclavicle", "clavicler"),
    "upper_arm.L": ("leftarm", "leftupperarm", "upperarml", "arml"),
    "upper_arm.R": ("rightarm", "rightupperarm", "upperarmr", "armr"),
    "forearm.L": ("leftforearm", "leftlowerarm", "forearml", "lowerarml"),
    "forearm.R": ("rightforearm", "rightlowerarm", "forearmr", "lowerarmr"),
    "hand.L": ("lefthand", "handl"),
    "hand.R": ("righthand", "handr"),
    "thigh.L": ("leftupleg", "leftthigh", "thighl", "uplegl"),
    "thigh.R": ("rightupleg", "rightthigh", "thighr", "uplegr"),
    "shin.L": ("leftleg", "leftlowerleg", "calfl", "shinl"),
    "shin.R": ("rightleg", "rightlowerleg", "calfr", "shinr"),
    "foot.L": ("leftfoot", "footl"),
    "foot.R": ("rightfoot", "footr"),
}
REQUIRED = (
    "pelvis", "spine", "chest", "neck", "head",
    "upper_arm.L", "upper_arm.R", "forearm.L", "forearm.R",
    "hand.L", "hand.R", "thigh.L", "thigh.R", "shin.L", "shin.R",
    "foot.L", "foot.R",
)


def inspect_glb_rig(data: bytes) -> dict[str, Any]:
    document = _read_glb_json(data)
    nodes = document.get("nodes") or []
    skins = document.get("skins") or []
    if not isinstance(nodes, list) or not isinstance(skins, list):
        raise RigCompatibilityError("GLB node or skin structure is invalid.")
    parent_by_index: dict[int, int] = {}
    for parent_index, node in enumerate(nodes):
        for child in node.get("children", []) if isinstance(node, dict) else []:
            if isinstance(child, int):
                parent_by_index[child] = parent_index
    candidates: list[dict[str, Any]] = []
    skin_count = 0
    for skin_index, skin in enumerate(skins):
        joints = skin.get("joints", []) if isinstance(skin, dict) else []
        if not isinstance(joints, list):
            continue
        skin_count += 1
        for node_index in joints:
            if not isinstance(node_index, int) or not 0 <= node_index < len(nodes):
                continue
            node = nodes[node_index] or {}
            if not isinstance(node, dict):
                continue
            name = str(node.get("name") or f"node_{node_index}")
            candidates.append({
                "name": name, "normalized": _normalize_bone_name(name),
                "node_index": node_index, "skin_index": skin_index,
                "parent_index": parent_by_index.get(node_index),
                "parent_name": (nodes[parent_by_index[node_index]].get("name")
                                if node_index in parent_by_index and isinstance(nodes[parent_by_index[node_index]], dict)
                                else None),
            })
    if not candidates:
        raise RigCompatibilityError("GLB contains no skinned humanoid joints.")
    bone_map: dict[str, str] = {}
    mapping_details: dict[str, dict[str, Any]] = {}
    used: set[str] = set()
    for canonical, aliases in ALIASES.items():
        matches = [item for alias in aliases for item in candidates if item["normalized"] == alias]
        match = next((item for item in matches if item["name"] not in used), None)
        if match:
            bone_map[canonical] = match["name"]
            mapping_details[canonical] = {k: match[k] for k in ("name", "node_index", "parent_name")}
            used.add(match["name"])
    missing = [name for name in REQUIRED if name not in bone_map]
    present = len(REQUIRED) - len(missing)
    coverage = round(present / len(REQUIRED) * 100, 1)
    morph_names: list[str] = []
    meshes = document.get("meshes") or []
    for mesh_index, mesh in enumerate(meshes if isinstance(meshes, list) else []):
        if not isinstance(mesh, dict):
            continue
        extras = mesh.get("extras") if isinstance(mesh.get("extras"), dict) else {}
        target_names = extras.get("targetNames") if isinstance(extras.get("targetNames"), list) else []
        target_count = max((len(primitive.get("targets") or []) for primitive in mesh.get("primitives", []) if isinstance(primitive, dict)), default=0)
        for target_index in range(target_count):
            candidate_name = target_names[target_index] if target_index < len(target_names) else f"{mesh.get('name') or 'mesh_' + str(mesh_index)}_morph_{target_index}"
            if isinstance(candidate_name, str) and candidate_name not in morph_names:
                morph_names.append(candidate_name)
    facial_report = calibrate_facial_rig(morph_names)
    animations = document.get("animations") or []
    has_animation = any(bool(item.get("channels")) for item in animations if isinstance(item, dict))
    compatible = not missing
    return {
        "format": "hifield_glb_rig_compatibility_v1",
        "glb_version": 2,
        "skin_count": skin_count,
        "joint_count": len(candidates),
        "animation_clip_count": len(animations),
        "has_embedded_animation": has_animation,
        "facial_rig_calibration": facial_report,
        "morph_target_names": morph_names,
        "bone_map": bone_map,
        "mapping_details": mapping_details,
        "required_bones": list(REQUIRED),
        "missing_required_bones": missing,
        "coverage_percent": coverage,
        "compatible_for_basic_choreography": compatible,
        "status": "compatible" if compatible else "partial",
        "all_joint_names": [item["name"] for item in candidates],
        "limitations": [
            "Name-based mapping cannot prove bone orientation, rest-pose alignment, roll axes or skin-weight quality.",
            "This report does not measure mesh deformation, hand articulation, foot locking, IK or facial controls.",
            "A complete name map is a prerequisite check, not production-rig certification; inspect the character in Blender.",
        ],
    }


def retarget_choreography(choreography: dict[str, Any], compatibility: dict[str, Any],
                          character_name: str | None = None) -> dict[str, Any]:
    if choreography.get("format") != "hifield_multi_character_choreography_v1":
        raise RigCompatibilityError("Expected a Hifield multi-character choreography document.")
    actors = choreography.get("actors") or []
    if character_name:
        actors = [actor for actor in actors if str(actor.get("character_name", "")).casefold() == character_name.casefold()]
    if len(actors) != 1:
        raise RigCompatibilityError("Select exactly one actor track by character_name for this rig.")
    if not compatibility.get("bone_map"):
        raise RigCompatibilityError("Run GLB rig compatibility inspection before retargeting.")
    actor = actors[0]
    frames = actor.get("keyframes") or []
    if not frames or len(frames) > 5000:
        raise RigCompatibilityError("Actor track must contain between 1 and 5000 keyframes.")
    bone_map = compatibility["bone_map"]
    output_frames = []
    missing_channels: set[str] = set()
    for frame in frames:
        source = frame.get("bone_rotation_euler") or {}
        mapped: dict[str, list[float]] = {}
        for canonical, angles in source.items():
            provider_name = bone_map.get(canonical)
            if provider_name is None:
                missing_channels.add(canonical)
                continue
            if not isinstance(angles, list) or len(angles) != 3:
                continue
            mapped[provider_name] = [round(float(value), 6) for value in angles]
        root_translation = frame.get("root_translation") or [0, 0, 0]
        root_rotation = frame.get("root_rotation_euler") or [0, 0, 0]
        if len(root_translation) != 3 or len(root_rotation) != 3:
            raise RigCompatibilityError("Root transforms must contain three values.")
        output_frames.append({
            "frame": int(frame.get("frame", len(output_frames))),
            "time_seconds": float(frame.get("time_seconds", 0)),
            "root_translation_y_up": [round(float(value), 6) for value in root_translation],
            "root_rotation_y_up": [round(float(value), 6) for value in root_rotation],
            "bone_rotation_euler_y_up": mapped,
            "action": frame.get("action"),
        })
    return {
        "format": "hifield_glb_retarget_v1",
        "character_name": actor.get("character_name"),
        "source_choreography_id": choreography.get("choreography_id"),
        "fps": int(choreography.get("fps", 24)),
        "duration_seconds": float(actor.get("duration_seconds", 0)),
        "compatibility_status": compatibility.get("status"),
        "coverage_percent": compatibility.get("coverage_percent", 0),
        "bone_map": bone_map,
        "frame_count": len(output_frames),
        "keyframes": output_frames,
        "unmapped_animation_channels": sorted(missing_channels),
        "requires_blender_validation": True,
        "limitations": [
            "Hifield Euler channels are mapped by semantic bone name only; provider rest-pose axes may differ.",
            "No IK, retarget pose solver, foot locking, collision handling or corrective blendshape generation is performed.",
            "Validate joint rotations and skin deformation in Blender before using this animation in a final film.",
        ],
    }
