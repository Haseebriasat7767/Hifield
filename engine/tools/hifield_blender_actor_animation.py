"""Import hifield_actor_animation_v1 packages into a selected Blender armature.

Usage: blender scene.blend --background --python hifield_blender_actor_animation.py -- package.json --actor "Maya"
"""
import bpy, json, sys
from pathlib import Path

def main():
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Provide actor animation package JSON after --")
    data=json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format")!="hifield_actor_animation_v1": raise SystemExit("Unsupported actor animation format.")
    actor_name=None
    if "--actor" in args:
        i=args.index("--actor")
        if i+1<len(args): actor_name=args[i+1]
    actor=next((a for a in data.get("actors",[]) if actor_name is None or a["character_name"]==actor_name),None)
    if actor is None: raise SystemExit("Actor track not found.")
    arm=bpy.context.object
    if arm is None or arm.type!="ARMATURE": raise SystemExit("Select the target actor armature.")
    scene=bpy.context.scene; scene.render.fps=int(data["fps"]); scene.frame_start=0
    scene.frame_end=max(1,round(float(data["duration_seconds"])*scene.render.fps))
    available=set(arm.pose.bones.keys()); applied=set(); missing=set()
    base={}
    for frame in actor["keyframes"]:
        number=int(frame["frame"]); scene.frame_set(number)
        for channel,value in frame.get("body_channels",{}).items():
            aliases=actor.get("bone_aliases",{}).get(channel,[])
            bone_name=next((n for n in aliases if n in available),None)
            if bone_name is None: missing.add(channel); continue
            bone=arm.pose.bones[bone_name]; bone.rotation_mode="XYZ"
            axis=2 if "yaw" in channel or "sway" in channel or "swing" in channel or "wrist_turn" in channel else 0
            if bone_name not in base: base[bone_name]=tuple(bone.rotation_euler)
            rotation=list(base[bone_name]); rotation[axis]+=float(value)
            bone.rotation_euler=rotation; bone.keyframe_insert(data_path="rotation_euler",frame=number,group=bone_name)
            applied.add(channel)
        for channel,value in frame.get("facial_channels",{}).items():
            aliases=actor.get("morph_aliases",{}).get(channel,[channel])
            found=False
            for obj in bpy.context.scene.objects:
                if obj.type!="MESH" or not obj.data.shape_keys: continue
                block=next((obj.data.shape_keys.key_blocks.get(alias) for alias in aliases if obj.data.shape_keys.key_blocks.get(alias)),None)
                if block:
                    block.value=max(0.0,min(1.0,float(value))); block.keyframe_insert(data_path="value",frame=number); found=True; break
            if found: applied.add(channel)
            else: missing.add(channel)
    scene.frame_set(0)
    print("Hifield actor animation imported:",actor["character_name"],"rig:",arm.name)
    print("Applied:",", ".join(sorted(applied)) or "none")
    if missing: print("Missing/unmapped channels:",", ".join(sorted(missing)))
    print("Review bone axes/rest pose and facial deformations before approval.")

if __name__=="__main__": main()
