import json
import sqlite3
import struct
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app import platform_services
from app.platform_services import CharacterRetargetRequest, inspect_character_rig_compatibility, retarget_character_choreography


def make_glb():
    names = ["Hips", "Spine", "Spine1", "Spine2", "Neck", "Head",
             "LeftShoulder", "LeftArm", "LeftForeArm", "LeftHand",
             "RightShoulder", "RightArm", "RightForeArm", "RightHand",
             "LeftUpLeg", "LeftLeg", "LeftFoot", "RightUpLeg", "RightLeg", "RightFoot"]
    nodes = [{"name": name} for name in names]
    for index, node in enumerate(nodes[:-1]):
        node["children"] = [index + 1]
    raw = json.dumps({"asset": {"version": "2.0"}, "nodes": nodes,
                      "skins": [{"joints": list(range(len(nodes)))}]}, separators=(",", ":")).encode()
    raw += b" " * ((4 - len(raw) % 4) % 4)
    return struct.pack("<4sII", b"glTF", 2, 20 + len(raw)) + struct.pack("<II", len(raw), 0x4E4F534A) + raw


class RigCompatibilityApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "platform.sqlite3"
        self.patch_db = patch.object(platform_services, "DB", self.database)
        self.patch_db.start()
        self.patch_settings = patch.object(platform_services, "settings", SimpleNamespace(media_dir=str(self.root)))
        self.patch_settings.start()
        platform_services.init_platform()
        self.asset = self.root / "characters" / "user-1" / "rig.glb"
        self.asset.parent.mkdir(parents=True)
        self.asset.write_bytes(make_glb())
        with sqlite3.connect(self.database) as conn:
            conn.execute(
                "INSERT INTO character_rig_generations(id,user_id,generation_id,provider_task_id,status,generation_json,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                ("rig-1", "user-1", "gen-1", "provider-1", "succeeded",
                 json.dumps({"rigged_asset_url": "/media/characters/user-1/rig.glb", "character_name": "Maya"}),
                 1, 1),
            )
        self.user = {"id": "user-1"}

    def tearDown(self):
        self.patch_settings.stop()
        self.patch_db.stop()
        self.temp.cleanup()

    def test_inspect_owned_rigged_glb(self):
        report = inspect_character_rig_compatibility("rig-1", self.user)
        self.assertEqual(report["status"], "compatible")
        self.assertEqual(report["character_name"], "Maya")
        self.assertEqual(report["coverage_percent"], 100)

    def test_retarget_saves_account_scoped_json_asset(self):
        choreography = {
            "format": "hifield_multi_character_choreography_v1",
            "choreography_id": "choreo-1",
            "fps": 24,
            "actors": [
                {
                    "character_name": "Maya",
                    "duration_seconds": 1,
                    "keyframes": [
                        {
                            "frame": 0,
                            "time_seconds": 0,
                            "root_translation": [0, 0, 0],
                            "root_rotation_euler": [0, 0, 0],
                            "bone_rotation_euler": {"upper_arm.L": [0.1, 0, 0]},
                        }
                    ],
                }
            ],
        }
        result = retarget_character_choreography(
            "rig-1", CharacterRetargetRequest(choreography=choreography), self.user
        )
        self.assertEqual(result["format"], "hifield_glb_retarget_v1")
        self.assertEqual(result["frame_count"], 1)
        saved = self.root / result["retarget_json_url"].removeprefix("/media/")
        self.assertTrue(saved.is_file())
        payload = json.loads(saved.read_text())
        self.assertEqual(payload["keyframes"][0]["bone_rotation_euler_y_up"]["LeftArm"], [0.1, 0, 0])

    def test_other_user_cannot_inspect_rig(self):
        with self.assertRaises(platform_services.HTTPException) as error:
            inspect_character_rig_compatibility("rig-1", {"id": "other-user"})
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
