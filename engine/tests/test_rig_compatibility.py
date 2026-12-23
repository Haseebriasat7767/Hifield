import json
import struct
import unittest
from pathlib import Path

from app.rig_compatibility import RigCompatibilityError, inspect_glb_rig, retarget_choreography


def make_glb(names):
    nodes = [{"name": name} for name in names]
    for index, node in enumerate(nodes[:-1]):
        node["children"] = [index + 1]
    document = {"asset": {"version": "2.0"}, "nodes": nodes,
                "skins": [{"joints": list(range(len(nodes)))}],
                "animations": [{"name": "idle", "channels": []}], "meshes": [{"name":"Face","extras":{"targetNames":["jawOpen","mouthClosed","mouthWide","mouthRound","mouthSmileLeft","mouthSmileRight","eyeBlinkLeft","eyeBlinkRight","browInnerUp"]},"primitives":[{"attributes":{"POSITION":0},"targets":[{},{},{},{},{},{},{},{},{}]}]}]}
    raw = json.dumps(document, separators=(",", ":")).encode("utf-8")
    raw += b" " * ((4 - len(raw) % 4) % 4)
    total = 12 + 8 + len(raw)
    return struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<II", len(raw), 0x4E4F534A) + raw


class RigCompatibilityTests(unittest.TestCase):
    def setUp(self):
        self.names = [
            "mixamorig:Hips", "mixamorig:Spine", "mixamorig:Spine1",
            "mixamorig:Spine2", "mixamorig:Neck", "mixamorig:Head",
            "mixamorig:LeftShoulder", "mixamorig:LeftArm",
            "mixamorig:LeftForeArm", "mixamorig:LeftHand",
            "mixamorig:RightShoulder", "mixamorig:RightArm",
            "mixamorig:RightForeArm", "mixamorig:RightHand",
            "mixamorig:LeftUpLeg", "mixamorig:LeftLeg", "mixamorig:LeftFoot",
            "mixamorig:RightUpLeg", "mixamorig:RightLeg", "mixamorig:RightFoot",
        ]
        self.compatibility = inspect_glb_rig(make_glb(self.names))

    def test_maps_mixamo_humanoid_to_hifield_channels(self):
        report = self.compatibility
        self.assertEqual(report["status"], "compatible")
        self.assertEqual(report["coverage_percent"], 100)
        self.assertEqual(report["bone_map"]["pelvis"], "mixamorig:Hips")
        self.assertEqual(report["bone_map"]["upper_arm.L"], "mixamorig:LeftArm")
        self.assertEqual(report["bone_map"]["thigh.R"], "mixamorig:RightUpLeg")
        self.assertEqual(report["joint_count"], len(self.names))

    def test_discovers_morph_targets_and_calibrates_facial_channels(self):
        report = self.compatibility
        facial = report["facial_rig_calibration"]
        self.assertEqual(facial["status"], "ready_for_preview")
        self.assertEqual(facial["morph_target_count"], 9)
        self.assertEqual(facial["mappings"]["jaw_open"]["targets"], ["jawOpen"])
        self.assertEqual(facial["mappings"]["smile"]["targets"], ["mouthSmileLeft", "mouthSmileRight"])
        self.assertIn("eyeBlinkLeft", report["morph_target_names"])

    def test_reports_missing_core_bones_without_false_compatibility(self):
        report = inspect_glb_rig(make_glb(["Hips", "Spine", "Head"]))
        self.assertEqual(report["status"], "partial")
        self.assertFalse(report["compatible_for_basic_choreography"])
        self.assertIn("foot.L", report["missing_required_bones"])

    def test_rejects_invalid_or_unskinned_glb(self):
        with self.assertRaises(RigCompatibilityError):
            inspect_glb_rig(b"not-a-glb")
        with self.assertRaises(RigCompatibilityError):
            inspect_glb_rig(make_glb([]))

    def test_retargets_actor_keyframes_to_provider_bone_names(self):
        choreography = {
            "format": "hifield_multi_character_choreography_v1",
            "choreography_id": "choreo-1", "fps": 24,
            "actors": [{
                "character_name": "Maya", "duration_seconds": 1,
                "keyframes": [{
                    "frame": 0, "time_seconds": 0,
                    "root_translation": [0.1, 0, 0.2],
                    "root_rotation_euler": [0, 0.2, 0],
                    "bone_rotation_euler": {
                        "upper_arm.L": [0.1, 0.2, 0.3],
                        "thigh.R": [0, 0.4, 0],
                        "nonexistent": [0, 0, 0],
                    },
                }],
            }, {"character_name": "Other", "keyframes": [{"frame": 0}]}],
        }
        result = retarget_choreography(choreography, self.compatibility, "Maya")
        self.assertEqual(result["format"], "hifield_glb_retarget_v1")
        self.assertEqual(result["frame_count"], 1)
        self.assertEqual(result["keyframes"][0]["bone_rotation_euler_y_up"]["mixamorig:LeftArm"], [0.1, 0.2, 0.3])
        self.assertEqual(result["keyframes"][0]["bone_rotation_euler_y_up"]["mixamorig:RightUpLeg"], [0, 0.4, 0])
        self.assertEqual(result["unmapped_animation_channels"], ["nonexistent"])

    def test_requires_one_matching_actor(self):
        choreography = {"format": "hifield_multi_character_choreography_v1", "actors": []}
        with self.assertRaises(RigCompatibilityError):
            retarget_choreography(choreography, self.compatibility, "Maya")

    def test_blender_bridge_scripts_are_valid_python(self):
        tools_dir = Path(__file__).resolve().parents[1] / "tools"
        for filename in ("hifield_blender_retarget_glb.py", "hifield_blender_rig_validation.py"):
            source_path = tools_dir / filename
            compile(source_path.read_text(encoding="utf-8"), str(source_path), "exec")

    def test_rejects_excessive_keyframes(self):
        choreography = {"format": "hifield_multi_character_choreography_v1", "actors": [{
            "character_name": "Maya", "keyframes": [{}] * 5001,
        }]}
        with self.assertRaises(RigCompatibilityError):
            retarget_choreography(choreography, self.compatibility, "Maya")


if __name__ == "__main__":
    unittest.main()
