"""Apply a Hifield action-blocking JSON track to a selected Blender armature.
Run: blender --background --python hifield_blender_action_blocking.py -- track.json
"""
import bpy, json, sys
from mathutils import Euler, Vector
args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
if not args: raise SystemExit("Provide an action-blocking JSON file after --")
with open(args[0],encoding="utf-8") as f: data=json.load(f)
arm=bpy.context.object
if arm is None or arm.type!="ARMATURE": raise RuntimeError("Select the target Hifield armature before running.")
scene=bpy.context.scene; fps=int(data.get("fps",24)); scene.render.fps=fps
scene.frame_start=0; scene.frame_end=max(1,len(data.get("keyframes",[]))-1)
bone_names=set(arm.data.bones.keys()); applied=set()
for item in data.get("keyframes",[]):
    frame=int(item["frame"]); scene.frame_set(frame)
    root=item.get("root_translation",[0,0,0])
    # Hifield Y-up -> Blender Z-up.
    arm.location=Vector((root[0],-root[2],root[1]))
    arm.keyframe_insert(data_path="location",frame=frame,group="Hifield Root Motion")
    rot=item.get("root_rotation_euler",[0,0,0])
    arm.rotation_euler=Euler((rot[0],-rot[2],rot[1]),"XYZ")
    arm.keyframe_insert(data_path="rotation_euler",frame=frame,group="Hifield Root Motion")
    for name,angles in item.get("bone_rotation_euler",{}).items():
        if name not in bone_names: continue
        pose=arm.pose.bones[name]; pose.rotation_mode="XYZ"
        # Starter local-axis mapping; target rig rest orientations may require calibration.
        pose.rotation_euler=Euler((angles[0],-angles[2],angles[1]),"XYZ")
        pose.keyframe_insert(data_path="rotation_euler",frame=frame,group=name); applied.add(name)
if arm.animation_data and arm.animation_data.action:
    for fc in arm.animation_data.action.fcurves:
        for key in fc.keyframe_points: key.interpolation="BEZIER"
print("Hifield action track applied. Bone channels:",", ".join(sorted(applied)))
print("Review local axes, root travel, foot contact and transitions on the target rig.")
