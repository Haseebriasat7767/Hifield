"""Apply Hifield full-body performance curves to a Hifield humanoid rig.

Usage:
  blender character.blend --background --python hifield_blender_performance_director.py -- performance_director.json

Missing rig bones are reported. Curves are additive to the imported rest pose.
"""
import bpy, json, sys
from pathlib import Path

CHANNEL_MAP = {
    "head_pitch": ("head", 0, 1.0), "head_yaw": ("head", 2, 1.0),
    "spine_pitch": ("spine", 0, 1.0), "spine_sway": ("spine", 2, 1.0),
    "pelvis_sway": ("pelvis", 2, 1.0), "hip_shift": ("pelvis", 0, 1.0),
    "clavicle_lift.L": ("clavicle.L", 0, 1.0), "clavicle_lift.R": ("clavicle.R", 0, 1.0),
    "upper_arm_swing.L": ("upper_arm.L", 2, 1.0), "upper_arm_swing.R": ("upper_arm.R", 2, 1.0),
    "elbow_bend.L": ("forearm.L", 0, 1.0), "elbow_bend.R": ("forearm.R", 0, 1.0),
    "wrist_turn.L": ("hand.L", 2, 1.0), "wrist_turn.R": ("hand.R", 2, 1.0),
    "knee_bend.L": ("shin.L", 0, 1.0), "knee_bend.R": ("shin.R", 0, 1.0),
    "foot_roll.L": ("foot.L", 0, 1.0), "foot_roll.R": ("foot.R", 0, 1.0),
}

def main():
    args=sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else []
    if not args: raise SystemExit("Pass a Hifield performance director JSON after --")
    data=json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format")!="hifield_character_performance_director_v1":
        raise SystemExit("Unsupported Hifield performance director format.")
    scene=bpy.context.scene
    scene.render.fps=int(data.get("fps",24))
    scene.frame_start=0
    scene.frame_end=max(1,int(data.get("keyframe_count",1))-1)
    rigs=[obj for obj in bpy.data.objects if obj.type=="ARMATURE"]
    if not rigs: raise SystemExit("No humanoid armature found in the Blender scene.")
    arm=next((obj for obj in rigs if "Hifield" in obj.name),rigs[0])
    base_rotations={}
    for bone_name,_,_ in CHANNEL_MAP.values():
        bone=arm.pose.bones.get(bone_name)
        if bone and bone_name not in base_rotations:
            bone.rotation_mode="XYZ"
            base_rotations[bone_name]=tuple(bone.rotation_euler)
    missing_bones=sorted({bone for bone,_,_ in CHANNEL_MAP.values() if arm.pose.bones.get(bone) is None})
    applied=set()
    for item in data.get("keyframes",[]):
        frame=int(item["frame"])
        channels=item.get("channels",{})
        for channel,(bone_name,axis,gain) in CHANNEL_MAP.items():
            bone=arm.pose.bones.get(bone_name)
            if bone is None: continue
            values=list(base_rotations[bone_name])
            values[axis]+=float(channels.get(channel,0.0))*gain
            bone.rotation_euler=values
            bone.keyframe_insert(data_path="rotation_euler",frame=frame)
            if channel in channels: applied.add(channel)
    scene.frame_set(0)
    print("Hifield performance applied:",arm.name)
    print("Style:",data.get("performance_style","conversational"))
    print("Animated channels:",", ".join(sorted(applied)) or "none")
    if missing_bones: print("Rig bones not present:",", ".join(missing_bones))
    print("Eye gaze channels are retained in JSON but require eye-control bones/rig mapping.")
    print("Frames:",scene.frame_end+1,"FPS:",scene.render.fps,"Duration:",data.get("duration_seconds"))

if __name__=="__main__":
    main()
