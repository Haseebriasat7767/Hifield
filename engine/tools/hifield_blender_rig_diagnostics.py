"""Hifield digital-actor rig compatibility diagnostics.

Usage:
  blender character.blend --background --python hifield_blender_rig_diagnostics.py -- [report.json]

Select the character armature in the current scene. This checks control presence,
not deformation quality, facial realism or production readiness.
"""
import bpy, json, sys
from pathlib import Path

EXPECTED_BODY = {
    "pelvis", "spine", "head", "upper_arm.L", "upper_arm.R",
    "forearm.L", "forearm.R", "hand.L", "hand.R",
    "thigh.L", "thigh.R", "shin.L", "shin.R",
}
EXPECTED_FACE = {
    "Jaw_Open", "Mouth_Wide", "Mouth_Round", "Mouth_Closed",
    "Teeth_Show", "Smile", "Frown", "Brow_Raise",
}
EXPECTED_EYES = {"Hifield_Eye_L", "Hifield_Eye_R", "Hifield_Iris_L", "Hifield_Iris_R"}

def main():
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    arm = bpy.context.object
    if arm is None or arm.type != "ARMATURE":
        raise RuntimeError("Select a Hifield character armature before running diagnostics.")
    bones = set(arm.data.bones.keys())
    body_mesh = bpy.data.objects.get("Hifield_Unified_Body")
    shape_keys = set()
    if body_mesh and body_mesh.type == "MESH" and body_mesh.data.shape_keys:
        shape_keys = set(body_mesh.data.shape_keys.key_blocks.keys())
    eyes = {name for name in EXPECTED_EYES if bpy.data.objects.get(name)}
    report = {
        "format": "hifield_digital_actor_rig_report_v1",
        "armature": arm.name,
        "bone_count": len(bones),
        "body_controls": {"present": sorted(EXPECTED_BODY & bones), "missing": sorted(EXPECTED_BODY - bones)},
        "facial_mesh": body_mesh.name if body_mesh else None,
        "facial_controls": {"present": sorted(EXPECTED_FACE & shape_keys), "missing": sorted(EXPECTED_FACE - shape_keys)},
        "eye_objects": {"present": sorted(eyes), "missing": sorted(EXPECTED_EYES - eyes)},
        "compatible": bool(body_mesh and not (EXPECTED_BODY - bones) and not (EXPECTED_FACE - shape_keys) and eyes == EXPECTED_EYES),
        "production_ready": False,
        "notes": [
            "Compatibility checks confirm named controls only; they do not measure topology, skinning quality, deformation ranges or eye tracking realism.",
            "The procedural base character remains a stylized blockout and requires animator inspection.",
            "Phoneme times are estimated within audio-aligned word intervals, not forced-aligned against acoustic phone boundaries.",
        ],
    }
    print(json.dumps(report, indent=2))
    if args:
        Path(args[0]).expanduser().resolve().write_text(json.dumps(report, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
