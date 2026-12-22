"""Import Hifield multi-character choreography JSON into Blender.
Select the matching armature, run once per actor using --actor NAME.
"""
import bpy,json,sys
from mathutils import Euler,Vector
args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
if not args: raise SystemExit("Provide choreography JSON after --")
path=args[0]; actor_name=None
if "--actor" in args:
    i=args.index("--actor")
    if i+1<len(args): actor_name=args[i+1]
with open(path,encoding="utf-8") as f: data=json.load(f)
arm=bpy.context.object
if arm is None or arm.type!="ARMATURE": raise RuntimeError("Select the target actor armature.")
track=next((a for a in data["actors"] if actor_name is None or a["character_name"]==actor_name),None)
if track is None: raise RuntimeError("Actor track not found.")
scene=bpy.context.scene; scene.render.fps=int(data["fps"])
scene.frame_start=0; scene.frame_end=max(1,len(track["keyframes"])-1)
available=set(arm.data.bones.keys()); applied=set()
for item in track["keyframes"]:
    frame=int(item["frame"]); scene.frame_set(frame)
    x,y,z=item["root_translation"]; arm.location=Vector((x,-z,y))
    rot=item["root_rotation_euler"]; arm.rotation_euler=Euler((rot[0],-rot[2],rot[1]),"XYZ")
    arm.keyframe_insert(data_path="location",frame=frame,group="Choreography Root")
    arm.keyframe_insert(data_path="rotation_euler",frame=frame,group="Choreography Root")
    for name,angles in item["bone_rotation_euler"].items():
        if name not in available: continue
        pb=arm.pose.bones[name]; pb.rotation_mode="XYZ"
        pb.rotation_euler=Euler((angles[0],-angles[2],angles[1]),"XYZ")
        pb.keyframe_insert(data_path="rotation_euler",frame=frame,group=name); applied.add(name)
if arm.animation_data and arm.animation_data.action:
    for fc in arm.animation_data.action.fcurves:
        for key in fc.keyframe_points: key.interpolation="BEZIER"
print("Imported actor:",track["character_name"],"| channels:",", ".join(sorted(applied)))
print("Repeat with each actor armature; all tracks share the same project FPS and timeline origin.")
