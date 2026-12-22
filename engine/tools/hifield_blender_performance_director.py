"""Apply Hifield Character Performance Director curves to a Hifield humanoid rig.

Usage:
  blender character.blend --background --python hifield_blender_performance_director.py -- performance_director.json
"""
import bpy, json, math, sys
from pathlib import Path

def main():
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Pass a Hifield performance director JSON after --")
    data=json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format")!="hifield_character_performance_director_v1":
        raise SystemExit("Unsupported Hifield performance director format.")
    scene=bpy.context.scene
    fps=int(data.get("fps",24))
    scene.render.fps=fps
    scene.frame_start=0
    scene.frame_end=max(1,int(data.get("keyframe_count",1))-1)
    rigs=[obj for obj in bpy.data.objects if obj.type=="ARMATURE"]
    if not rigs: raise SystemExit("No Hifield humanoid armature found in the Blender scene.")
    arm=next((obj for obj in rigs if "Hifield" in obj.name),rigs[0])
    mapping={"head_pitch":("head",0),"head_yaw":("head",2)}
    found=set()
    missing=set()
    base_rotations={
        name:tuple(arm.pose.bones[name].rotation_euler)
        for name in ("head","upper_arm.L","upper_arm.R")
        if arm.pose.bones.get(name)
    }
    for item in data.get("keyframes",[]):
        frame=int(item["frame"])
        channels=item.get("channels",{})
        for channel,(bone_name,axis) in mapping.items():
            bone=arm.pose.bones.get(bone_name)
            if bone is None:
                missing.add(bone_name)
                continue
            bone.rotation_mode="XYZ"
            angles=list(base_rotations.get(bone_name,(0.0,0.0,0.0)))
            angles[axis]+=float(channels.get(channel,0.0))
            bone.rotation_euler=angles
            bone.keyframe_insert(data_path="rotation_euler",frame=frame)
            found.add(channel)
        intensity=max(0.0,min(1.0,float(channels.get("gesture_intensity",0.0))))
        for bone_name,sign in (("upper_arm.L",1.0),("upper_arm.R",-1.0)):
            bone=arm.pose.bones.get(bone_name)
            if bone is None:
                missing.add(bone_name)
                continue
            bone.rotation_mode="XYZ"
            angles=list(base_rotations.get(bone_name,(0.0,0.0,0.0)))
            angles[1]+=sign*math.radians(9.0)*intensity
            bone.rotation_euler=angles
            bone.keyframe_insert(data_path="rotation_euler",frame=frame)
            found.add("gesture_intensity")
    scene.frame_set(0)
    print("Hifield performance direction applied to:",arm.name)
    print("Animated controls:",", ".join(sorted(found)) or "none")
    if missing: print("Missing rig bones:",", ".join(sorted(missing)))
    print("Frames:",scene.frame_end+1,"FPS:",fps,"Duration:",data.get("duration_seconds"))
    print("Acoustic analysis:",data.get("timing_method"))

if __name__=="__main__":
    main()
