"""Blender importer for Hifield procedural 3D humanoid rig manifests.

Usage:
  blender --background --python hifield_blender_rig_import.py -- rig_manifest.json

Creates a rest-pose armature only. Mesh binding/weights and animation retargeting
are intentionally separate production steps.
"""
import bpy
import json
import sys
from pathlib import Path


def input_path():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args:
        raise SystemExit("Pass a Hifield rig manifest JSON path after --")
    return Path(args[0]).expanduser().resolve()


def main():
    path = input_path()
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if manifest.get("format") != "hifield_humanoid_rig_v1":
        raise SystemExit("Unsupported Hifield rig manifest format.")

    arm_data = bpy.data.armatures.new("Hifield_3D_Humanoid")
    arm_obj = bpy.data.objects.new(manifest.get("character_name", "Hifield Character") + "_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")

    edit_bones = {}
    for item in manifest.get("bones", []):
        head = item.get("head") or [0, 0, 0]
        tail = item.get("tail") or [0, 0.08, 0]
        bone = arm_data.edit_bones.new(item["name"])
        # Convert Hifield right-handed Y-up coordinates to Blender's Z-up scene.
        def blender_space(point):
            x, y, z = (float(v) for v in point)
            return (x, -z, y)
        bone.head = blender_space(head)
        bone.tail = blender_space(tail)
        if (bone.tail - bone.head).length < 0.005:
            bone.tail.y += 0.03
        edit_bones[item["name"]] = bone

    for item in manifest.get("bones", []):
        parent = item.get("parent")
        if parent and parent in edit_bones and item["name"] in edit_bones:
            edit_bones[item["name"]].parent = edit_bones[parent]

    bpy.ops.object.mode_set(mode="OBJECT")
    arm_obj.show_in_front = True
    arm_data.display_type = "OCTAHEDRAL"
    arm_obj["hifield_rig_format"] = manifest["format"]
    arm_obj["hifield_character_name"] = manifest.get("character_name", "")
    arm_obj["hifield_note"] = "Rest-pose skeleton only; no mesh skinning or animation applied."
    print("Hifield 3D rig created:", arm_obj.name, "bones:", len(arm_data.bones))


if __name__ == "__main__":
    main()
