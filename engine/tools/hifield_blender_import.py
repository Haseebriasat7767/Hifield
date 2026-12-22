"""Blender helper for Hifield 2D skeletal animation JSON.

Run from Blender's Scripting workspace:
    blender --background --python hifield_blender_import.py -- animation.json

Creates a 2D armature in the XY plane and keys joint/bone rotations. Review
the generated rig and adjust scale/orientation for your scene before rendering.
"""
import bpy
import json
import math
import sys
from pathlib import Path

JOINT_PARENTS = {
    "nose":"left_shoulder", "left_eye":"nose", "right_eye":"nose",
    "left_ear":"left_eye", "right_ear":"right_eye",
    "left_shoulder":"left_hip", "right_shoulder":"right_hip",
    "left_elbow":"left_shoulder", "right_elbow":"right_shoulder",
    "left_wrist":"left_elbow", "right_wrist":"right_elbow",
    "left_knee":"left_hip", "right_knee":"right_hip",
    "left_ankle":"left_knee", "right_ankle":"right_knee"
}


def get_input_path():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if args:
        return Path(args[0]).expanduser().resolve()
    raise SystemExit("Pass the animation JSON path after --")


def main():
    path = get_input_path()
    data = json.loads(path.read_text(encoding="utf-8"))
    frames = data.get("frames") or []
    if not frames:
        raise SystemExit("Animation JSON contains no keyframes.")

    arm_data = bpy.data.armatures.new("Hifield_2D_Armature")
    arm_obj = bpy.data.objects.new("Hifield_Character_Rig", arm_data)
    bpy.context.collection.objects.link(arm_obj)
    bpy.context.view_layer.objects.active = arm_obj
    arm_obj.select_set(True)
    bpy.ops.object.mode_set(mode="EDIT")
    edit_bones = {}
    first = frames[0]["joints"]

    def point(name):
        value = first.get(name)
        if not value:
            return None
        return ((float(value["x"]) - 0.5) * 8.0, (0.5 - float(value["y"])) * 8.0, 0.0)

    # Build parent chains from hips/shoulders outward. Bones are deliberately
    # unconnected so missing landmarks do not force Blender to distort the rig.
    order = ["left_hip","right_hip","left_shoulder","right_shoulder","nose",
             "left_eye","right_eye","left_ear","right_ear","left_elbow",
             "right_elbow","left_wrist","right_wrist","left_knee","right_knee",
             "left_ankle","right_ankle"]
    for name in order:
        head = point(JOINT_PARENTS[name])
        tail = point(name)
        if head is None or tail is None:
            continue
        dx, dy = tail[0]-head[0], tail[1]-head[1]
        if math.hypot(dx, dy) < 0.015:
            continue
        bone = arm_data.edit_bones.new("HF_"+name)
        bone.head = head
        bone.tail = tail
        parent_name = JOINT_PARENTS[name]
        parent_bone = edit_bones.get(parent_name)
        if parent_bone:
            bone.parent = parent_bone
        edit_bones[name] = bone

    bpy.ops.object.mode_set(mode="OBJECT")
    for name in edit_bones:
        pose = arm_obj.pose.bones.get("HF_"+name)
        if pose:
            pose.rotation_mode = "XYZ"

    scene = bpy.context.scene
    fps = scene.render.fps / scene.render.fps_base
    start_frame = scene.frame_start
    for index, sample in enumerate(frames):
        frame_number = start_frame + round(float(sample.get("time_seconds", index / max(fps,1))) * fps)
        joints = sample.get("joints", {})
        for name in edit_bones:
            parent_name = JOINT_PARENTS[name]
            a, b = joints.get(parent_name), joints.get(name)
            if not a or not b:
                continue
            dx = (float(b["x"])-float(a["x"])) * 8.0
            dy = -(float(b["y"])-float(a["y"])) * 8.0
            pose = arm_obj.pose.bones.get("HF_"+name)
            if not pose or math.hypot(dx,dy) < 0.001:
                continue
            # Bone local Y axis points along its rest direction; this 2D delta
            # rotates around Z. Rotation is an approximation for this XY rig.
            rest = edit_bones[name]
            rest_dx = rest.tail.x-rest.head.x
            rest_dy = rest.tail.y-rest.head.y
            rest_angle = math.atan2(rest_dx, rest_dy)
            target_angle = math.atan2(dx, dy)
            pose.rotation_euler[2] = target_angle - rest_angle
            pose.keyframe_insert(data_path="rotation_euler", frame=frame_number, group="Hifield Motion")

    scene.frame_start = start_frame
    scene.frame_end = max(start_frame + 1, max(
        start_frame + round(float(f.get("time_seconds", 0))*fps) for f in frames
    ))
    arm_obj["hifield_source"] = str(path)
    arm_obj["hifield_format"] = data.get("format", "unknown")
    print("Hifield: created 2D armature with", len(edit_bones), "bones and", len(frames), "source keyframes.")
    print("Review bone orientation, proportions, and motion in Blender before production use.")


if __name__ == "__main__":
    main()
