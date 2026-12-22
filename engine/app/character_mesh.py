"""Procedural low-poly humanoid mesh manifest and facial control schema.

The manifest describes a stylized mannequin assembled from bone-aligned ellipsoids.
A Blender adapter builds actual mesh objects and binds each segment to its rig bone.
"""
from __future__ import annotations
from typing import Any
import re

MESH_FORMAT = "hifield_character_mesh_v1"

def create_character_mesh_manifest(project_id: str, rig_manifest: dict[str, Any], style: str = "cinematic_stylized") -> dict[str, Any]:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", project_id or ""):
        raise ValueError("Invalid project id.")
    if rig_manifest.get("project_id") != project_id or rig_manifest.get("format") != "hifield_humanoid_rig_v1":
        raise ValueError("A matching Hifield humanoid rig manifest is required.")
    allowed = {"cinematic_stylized", "realistic_blockout", "toon"}
    if style not in allowed:
        raise ValueError("Unsupported character mesh style.")
    bones = {b["name"]: b for b in rig_manifest.get("bones", [])}
    # Every segment is a separate deformable mesh component. The Blender importer
    # aligns an ellipsoid to its bone and assigns normalized weight 1.0 to that bone.
    parts = []
    for name, bone in bones.items():
        if name == "root" or not bone.get("deform", True):
            continue
        head, tail = bone["head"], bone["tail"]
        length = sum((float(tail[i])-float(head[i]))**2 for i in range(3)) ** 0.5
        if length < 0.025:
            continue
        radius = {
            "pelvis": 0.105, "spine": 0.095, "neck": 0.065, "head": 0.125,
            "upper_arm": 0.055, "forearm": 0.043, "hand": 0.045,
            "thigh": 0.085, "shin": 0.060, "foot": 0.055,
            "hip": 0.075,
        }.get(bone.get("kind"), 0.045)
        parts.append({
            "name": "mesh_" + name.replace(".", "_"),
            "bone": name, "head": head, "tail": tail,
            "radius": radius, "length": length,
            "shape": "ellipsoid_segment", "segments": 16, "rings": 8,
            "material_slot": "skin",
        })
    facial_controls = [
        {"name":"blink.L","range":[0,1],"region":"left_eye","deformation":"close eyelid"},
        {"name":"blink.R","range":[0,1],"region":"right_eye","deformation":"close eyelid"},
        {"name":"jaw_open","range":[0,1],"region":"jaw","deformation":"lower jaw"},
        {"name":"smile","range":[-1,1],"region":"mouth_corners","deformation":"raise or lower mouth corners"},
        {"name":"brow_raise","range":[0,1],"region":"brows","deformation":"raise eyebrows"},
    ]
    return {
        "format": MESH_FORMAT, "project_id": project_id,
        "character_name": rig_manifest.get("character_name", "Hifield Character"),
        "rig_manifest_id": rig_manifest.get("manifest_id"),
        "style": style, "mesh_method": "bone-aligned low-poly ellipsoid components",
        "rig": {"bones": rig_manifest.get("bones", []), "coordinate_system": rig_manifest.get("coordinate_system", {})},
        "parts": parts, "part_count": len(parts),
        "facial_controls": facial_controls,
        "materials": [{"name":"skin","base_color":[0.55,0.34,0.25,1.0],"roughness":0.72}],
        "binding": {"method":"per-segment rigid vertex groups","weight_per_segment":1.0,"armature_modifier":True},
        "limitations": [
            "This is a procedural mannequin/blockout, not a photorealistic generated human.",
            "Each body segment is rigidly weighted to one bone; smooth cross-joint skin weights are not yet generated.",
            "Facial controls are declared in the manifest; production facial geometry and shape-key drivers are not yet implemented.",
            "Hands, fingers, clothing, hair, eyes and detailed anatomy require later mesh-generation passes.",
        ],
    }
