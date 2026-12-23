"""Import unified Hifield audio-driven facial and body acting into Blender.

Usage:
  blender character.blend --background --python hifield_blender_audio_acting.py -- acting.json

Select the target Hifield humanoid armature before running. Facial shape keys are
looked up by the standard Hifield object/key names; body and gaze use pose bones.
"""
import bpy, json, sys
from pathlib import Path
from mathutils import Vector

BODY_MAP = {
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

FACE_ALIASES = {
    "jaw_open": ["Jaw_Open", "jawOpen", "jaw_open", "viseme_aa"],
    "mouth_wide": ["Mouth_Wide", "mouthWide", "mouth_wide", "viseme_ih"],
    "mouth_round": ["Mouth_Round", "mouthRound", "mouth_round", "viseme_ou"],
    "mouth_closed": ["Mouth_Closed", "mouthClosed", "mouth_closed", "viseme_mbp"],
    "mouth_pucker": ["Mouth_Pucker", "mouthPucker", "mouth_pucker"],
    "mouth_funnel": ["Mouth_Funnel", "mouthFunnel", "mouth_funnel"],
    "lip_press": ["Mouth_Press", "mouthPress", "lip_press"],
    "teeth_show": ["Teeth_Show", "teeth_show"],
    "tongue_out": ["Tongue_Out", "tongueOut", "tongue_out"],
    "lower_lip_down": ["Lower_Lip_Down", "mouthLowerDownLeft", "mouthLowerDownRight"],
    "smile": ["Smile", "smile", "mouthSmileLeft", "mouthSmileRight"],
    "frown": ["Frown", "frown", "mouthFrownLeft", "mouthFrownRight"],
    "brow_raise": ["Brow_Raise", "brow_raise", "browInnerUp"],
    "brow_furrow": ["Brow_Furrow", "brow_furrow", "browDownLeft", "browDownRight"],
    "cheek_raise": ["Cheek_Raise", "cheek_raise", "cheekSquintLeft", "cheekSquintRight"],
    "eye_squint": ["Eye_Squint", "eye_squint", "eyeSquintLeft", "eyeSquintRight"],
    "eye_wide": ["Eye_Wide", "eye_wide", "eyeWideLeft", "eyeWideRight"],
    "nose_wrinkle": ["Nose_Wrinkle", "nose_wrinkle", "noseSneerLeft", "noseSneerRight"],
    "upper_lip_raise": ["Upper_Lip_Raise", "upper_lip_raise", "mouthUpperUpLeft", "mouthUpperUpRight"],
    "jaw_tension": ["Jaw_Tension", "jaw_tension"],
    "smirk": ["Smirk", "smirk", "mouthSmileLeft"],
    "blink.L": ["Blink_L", "blink.L", "eyeBlinkLeft"],
    "blink.R": ["Blink_R", "blink.R", "eyeBlinkRight"],
}
FACE_MAP = {
    "jaw_open": ("Hifield_Unified_Body", "Jaw_Open"),
    "mouth_wide": ("Hifield_Unified_Body", "Mouth_Wide"),
    "mouth_round": ("Hifield_Unified_Body", "Mouth_Round"),
    "mouth_closed": ("Hifield_Unified_Body", "Mouth_Closed"),
    "mouth_pucker": ("Hifield_Unified_Body", "Mouth_Pucker"),
    "mouth_funnel": ("Hifield_Unified_Body", "Mouth_Funnel"),
    "lip_press": ("Hifield_Unified_Body", "Mouth_Press"),
    "tongue_out": ("Hifield_Unified_Body", "Tongue_Out"),
    "lower_lip_down": ("Hifield_Unified_Body", "Lower_Lip_Down"),
    "teeth_show": ("Hifield_Unified_Body", "Teeth_Show"),
    "smile": ("Hifield_Unified_Body", "Smile"),
    "frown": ("Hifield_Unified_Body", "Frown"),
    "brow_raise": ("Hifield_Unified_Body", "Brow_Raise"),
    "brow_furrow": ("Hifield_Unified_Body", "Brow_Furrow"),
    "cheek_raise": ("Hifield_Unified_Body", "Cheek_Raise"),
    "eye_squint": ("Hifield_Unified_Body", "Eye_Squint"),
    "eye_wide": ("Hifield_Unified_Body", "Eye_Wide"),
    "nose_wrinkle": ("Hifield_Unified_Body", "Nose_Wrinkle"),
    "upper_lip_raise": ("Hifield_Unified_Body", "Upper_Lip_Raise"),
    "jaw_tension": ("Hifield_Unified_Body", "Jaw_Tension"),
    "smirk": ("Hifield_Unified_Body", "Smirk"),
    "blink.L": ("Hifield_Eye_L", "Blink"),
    "blink.R": ("Hifield_Eye_R", "Blink"),
}


def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    if not args:
        raise SystemExit("Pass an audio-driven acting JSON after --")
    data = json.loads(Path(args[0]).expanduser().resolve().read_text(encoding="utf-8"))
    if data.get("format") != "hifield_audio_driven_acting_v1":
        raise SystemExit("Unsupported Hifield audio-driven acting format.")
    arm = bpy.context.object
    if arm is None or arm.type != "ARMATURE":
        raise RuntimeError("Select the target Hifield humanoid armature.")
    scene = bpy.context.scene
    scene.render.fps = int(data.get("fps", 24))
    scene.frame_start = 0
    scene.frame_end = max(1, int(data.get("keyframe_count", 1)) - 1)
    available = set(arm.data.bones.keys())
    found_body, missing_body, found_face, missing_face = set(), set(), set(), set()
    iris_objects = {side: bpy.data.objects.get("Hifield_Iris_" + side) for side in ("L", "R")}
    iris_base = {side: obj.location.copy() for side, obj in iris_objects.items() if obj is not None}
    missing_eyes = {side for side, obj in iris_objects.items() if obj is None}

    for item in data.get("keyframes", []):
        frame = int(item["frame"])
        scene.frame_set(frame)
        for channel, value in item.get("body_channels", {}).items():
            mapping = BODY_MAP.get(channel)
            if not mapping:
                continue
            bone_name, axis, scale = mapping
            bone = arm.pose.bones.get(bone_name)
            if bone is None:
                missing_body.add(channel)
                continue
            bone.rotation_mode = "XYZ"
            bone.rotation_euler[axis] = float(value) * scale
            bone.keyframe_insert(data_path="rotation_euler", frame=frame, group="Hifield Audio Acting")
            found_body.add(channel)
        # The starter character binds iris objects to the head. Animate their
        # local positions so gaze remains visible without dedicated eye bones.
        gaze_x = float(item.get("body_channels", {}).get("gaze_x", 0.0))
        gaze_y = float(item.get("body_channels", {}).get("gaze_y", 0.0))
        for side, iris in iris_objects.items():
            if iris is None:
                continue
            iris.location = iris_base[side] + Vector((gaze_x * 0.055, 0.0, gaze_y * 0.055))
            iris.keyframe_insert(data_path="location", frame=frame, group="Hifield Eye Gaze")
            found_body.add("gaze_x")
            found_body.add("gaze_y")
        facial_channels = item.get("facial_channels", {})
        for channel, value in facial_channels.items():
            target = FACE_MAP.get(channel)
            if not target:
                continue
            obj = bpy.data.objects.get(target[0])
            key_data = obj.data.shape_keys if obj and obj.type == "MESH" else None
            block = key_data.key_blocks.get(target[1]) if key_data else None
            if block is None:
                aliases = FACE_ALIASES.get(channel, [target[1]])
                for candidate in bpy.data.objects:
                    candidate_keys = candidate.data.shape_keys if candidate.type == "MESH" else None
                    if not candidate_keys:
                        continue
                    matched = next((name for name in aliases if name in candidate_keys.key_blocks), None)
                    if matched:
                        obj, key_data = candidate, candidate_keys
                        block = key_data.key_blocks.get(matched)
                        break
            if block is None:
                missing_face.add(channel)
                continue
            block.value = max(0.0, min(1.0, float(value)))
            block.keyframe_insert(data_path="value", frame=frame, group="Hifield Audio Face")
            found_face.add(channel)

    scene.frame_set(0)
    print("Hifield audio-driven acting import complete.")
    print("Character:", data.get("character_name"), "Dialogue:", data.get("dialogue", "")[:120])
    print("Frames:", scene.frame_end + 1, "FPS:", scene.render.fps, "Duration:", data.get("duration_seconds"))
    print("Body/gaze channels:", ", ".join(sorted(found_body)) or "none")
    print("Facial channels:", ", ".join(sorted(found_face)) or "none")
    if missing_body:
        print("Missing armature bones:", ", ".join(sorted(missing_body)))
    if missing_face:
        print("Missing shape keys:", ", ".join(sorted(missing_face)))
    if missing_eyes:
        print("Missing iris objects for gaze:", ", ".join(sorted(missing_eyes)))
    print("Phoneme timeline:", data.get("phoneme_timeline", {}).get("method", "not supplied"), "(", data.get("phoneme_timeline", {}).get("phoneme_count", 0), "phones )")
    print("Authored facial beats:", len(data.get("facial_performance", {}).get("beats", [])))
    print("Facial controls are applied only when matching shape keys exist.")
    print("Review generated curves and rig constraints before final render.")


if __name__ == "__main__":
    main()
