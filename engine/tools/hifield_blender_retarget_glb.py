"""Import a Hifield retarget JSON onto a provider-rigged GLB in Blender.

Usage:
  blender --background --python engine/tools/hifield_blender_retarget_glb.py -- \
    character_rigged.glb retarget.json [output_prefix]

The tool preserves the input GLB, creates a .blend working file and exports an
animated .glb. It is a name-mapped Euler-channel bridge, not a rest-pose solver.
"""
import bpy
import json
import math
import os
import sys
from mathutils import Euler, Vector


def arguments():
    values = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if len(values) < 2:
        raise SystemExit("Provide rigged GLB and Hifield retarget JSON after --.")
    return values[0], values[1], values[2] if len(values) > 2 else None


def main():
    source_glb, retarget_json, prefix = arguments()
    with open(retarget_json, encoding="utf-8") as handle:
        data = json.load(handle)
    if data.get("format") != "hifield_glb_retarget_v1":
        raise RuntimeError("Unsupported Hifield retarget document.")
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    bpy.ops.import_scene.gltf(filepath=os.path.abspath(source_glb))
    armatures = [obj for obj in bpy.context.scene.objects if obj.type == "ARMATURE"]
    if not armatures:
        raise RuntimeError("The imported GLB contains no armature object.")
    armature = max(armatures, key=lambda item: len(item.data.bones))
    available = set(armature.data.bones.keys())
    bone_map = data.get("bone_map") or {}
    mapped = {canonical: provider for canonical, provider in bone_map.items() if provider in available}
    if not mapped:
        raise RuntimeError("No compatible semantic bone names were found in the imported armature.")
    missing = sorted(set(bone_map.values()) - available)
    scene = bpy.context.scene
    scene.render.fps = int(data.get("fps", 24))
    frames = data.get("keyframes") or []
    if not frames:
        raise RuntimeError("Retarget document has no keyframes.")
    scene.frame_start = min(int(frame.get("frame", 0)) for frame in frames)
    scene.frame_end = max(int(frame.get("frame", 0)) for frame in frames)
    armature.animation_data_create()
    for frame_data in frames:
        frame = int(frame_data.get("frame", 0))
        scene.frame_set(frame)
        translation = frame_data.get("root_translation_y_up", [0, 0, 0])
        rotation = frame_data.get("root_rotation_y_up", [0, 0, 0])
        armature.location = Vector((translation[0], -translation[2], translation[1]))
        armature.rotation_mode = "XYZ"
        armature.rotation_euler = Euler((rotation[0], -rotation[2], rotation[1]), "XYZ")
        armature.keyframe_insert(data_path="location", frame=frame, group="Hifield Root Motion")
        armature.keyframe_insert(data_path="rotation_euler", frame=frame, group="Hifield Root Motion")
        channels = frame_data.get("bone_rotation_euler_y_up") or {}
        for provider_name, angles in channels.items():
            if provider_name not in available or len(angles) != 3:
                continue
            pose_bone = armature.pose.bones.get(provider_name)
            if pose_bone is None:
                continue
            pose_bone.rotation_mode = "XYZ"
            pose_bone.rotation_euler = Euler((angles[0], -angles[2], angles[1]), "XYZ")
            pose_bone.keyframe_insert(data_path="rotation_euler", frame=frame, group=provider_name)
    if armature.animation_data and armature.animation_data.action:
        for curve in armature.animation_data.action.fcurves:
            for point in curve.keyframe_points:
                point.interpolation = "BEZIER"
    output_prefix = prefix or os.path.splitext(os.path.abspath(source_glb))[0] + "_hifield"
    blend_path = output_prefix + ".blend"
    glb_path = output_prefix + ".glb"
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    bpy.ops.object.select_all(action="DESELECT")
    armature.select_set(True)
    bpy.context.view_layer.objects.active = armature
    bpy.ops.export_scene.gltf(filepath=glb_path, export_format="GLB", export_animations=True, export_skins=True)
    print("Hifield retarget complete:", data.get("character_name"))
    print("Mapped semantic channels:", len(mapped), "| missing provider bones:", missing)
    print("Blend:", blend_path, "| Animated GLB:", glb_path)
    print("Review rest-pose alignment, limb axes, skin deformation and foot contact before final use.")


if __name__ == "__main__":
    main()
