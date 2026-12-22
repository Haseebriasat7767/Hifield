"""Build a Hifield low-poly character blockout in Blender from a mesh manifest.

Usage:
  blender --background --python hifield_blender_character_import.py -- character_mesh.json
Creates a deforming armature plus bone-aligned ellipsoid mesh segments.
"""
import bpy, json, math, sys
from pathlib import Path
from mathutils import Vector

def to_blender(point):
    # Hifield manifests are Y-up with +Z forward; Blender scenes are Z-up.
    x, y, z = (float(v) for v in point)
    return Vector((x, -z, y))

def main():
    args = sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Pass a Hifield character mesh manifest JSON path after --")
    data=json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format") != "hifield_character_mesh_v1": raise SystemExit("Unsupported Hifield mesh manifest.")
    rig = data.get("rig")
    if not rig:
        rig_path = data.get("rig_manifest_path")
        if not rig_path: raise SystemExit("Mesh manifest must embed rig data or include rig_manifest_path.")
        rig=json.loads(Path(rig_path).expanduser().resolve().read_text(encoding="utf-8"))
    collection=bpy.context.collection
    arm_data=bpy.data.armatures.new("Hifield_Character_Armature")
    arm=bpy.data.objects.new(data.get("character_name","Hifield Character")+"_Rig",arm_data)
    collection.objects.link(arm); bpy.context.view_layer.objects.active=arm; arm.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    created={}
    for spec in rig.get("bones",[]):
        bone=arm_data.edit_bones.new(spec["name"])
        bone.head=to_blender(spec["head"]); bone.tail=to_blender(spec["tail"])
        if (bone.tail-bone.head).length<0.01: bone.tail=bone.head+Vector((0,0.03,0))
        created[bone.name]=bone
    for spec in rig.get("bones",[]):
        if spec.get("parent") in created: created[spec["name"]].parent=created[spec["parent"]]
    bpy.ops.object.mode_set(mode="OBJECT")
    mat=bpy.data.materials.get("Hifield_Skin") or bpy.data.materials.new("Hifield_Skin")
    mat.diffuse_color=(0.55,0.34,0.25,1)
    for part in data.get("parts",[]):
        a=to_blender(part["head"]); b=to_blender(part["tail"]); axis=b-a
        if axis.length<0.02: continue
        mid=(a+b)*0.5
        bpy.ops.mesh.primitive_uv_sphere_add(segments=int(part.get("segments",16)), ring_count=int(part.get("rings",8)), location=mid)
        obj=bpy.context.object; obj.name=part["name"]
        obj.scale=(float(part["radius"]),float(part["radius"]),axis.length*0.58)
        obj.rotation_mode="QUATERNION"; obj.rotation_quaternion=Vector((0,0,1)).rotation_difference(axis.normalized())
        bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
        obj.data.materials.append(mat)
        group=obj.vertex_groups.new(name=part["bone"])
        group.add(list(range(len(obj.data.vertices))),1.0,"REPLACE")
        modifier=obj.modifiers.new("Hifield_Armature","ARMATURE"); modifier.object=arm
        obj.parent=arm
    arm.show_in_front=True
    bpy.context.view_layer.objects.active=arm
    arm.select_set(True)
    print("Hifield blockout created:",len(data.get("parts",[])),"mesh segments")
if __name__=="__main__": main()
