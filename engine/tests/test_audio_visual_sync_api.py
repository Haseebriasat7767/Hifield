import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from app import platform_services as services


class AudioVisualSyncApiTests(unittest.TestCase):
    def test_review_requires_acknowledged_human_approval_and_becomes_stale(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(services, "DB", database):
                services.init_platform()
                now = time.time()
                payload = {"plan_id": "plan-1", "shot": {"shot_id": "shot-1", "duration_seconds": 4},
                           "assembly_sequence": [{"shot_id": "shot-1"}]}
                result = {"shot_id": "shot-1", "video_url": "/media/shot.mp4", "duration_seconds": 4}
                with services.db() as conn:
                    conn.execute(
                        "INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        ("job-1", "user-1", "orchestrator_shot", json.dumps(payload), "succeeded", 1, now, now, None, json.dumps(result), None),
                    )
                    asset = {"id": "dialogue-1", "url": "/media/dialogue.mp3", "character": "Maya", "start": 3, "duration": 2}
                    conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                                 ("dialogue-1", "user-1", "plan-1", "dialogue", json.dumps(asset), now))
                    acting = {"acting_id": "acting-1", "dialogue_asset_id": "dialogue-1", "duration_seconds": 2, "keyframe_count": 48, "aligned_words": [], "phoneme_timeline": {"phoneme_count": 8}}
                    conn.execute("INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                                 ("acting-1", "user-1", "plan-1", json.dumps(acting), now))
                user = {"id": "user-1"}
                report = services.create_audio_visual_sync_review("plan-1", services.AudioVisualSyncRequest(), user)
                self.assertEqual(report["review_status"], "awaiting_human_approval")
                with self.assertRaises(HTTPException) as error:
                    services.approve_audio_visual_sync_review("plan-1", services.AudioVisualSyncApproval(note="Reviewed the report"), user)
                self.assertEqual(error.exception.status_code, 409)
                approved = services.approve_audio_visual_sync_review(
                    "plan-1", services.AudioVisualSyncApproval(note="Reviewed the report", acknowledge_flags=True), user
                )
                self.assertEqual(approved["status"], "approved")
                with services.db() as conn:
                    asset["start"] = 1.5
                    conn.execute("UPDATE plan_audio_assets SET asset_json=? WHERE id='dialogue-1'", (json.dumps(asset),))
                saved = services.get_audio_visual_sync_review("plan-1", user)
                self.assertTrue(saved["stale"])
                self.assertEqual(saved["review_status"], "stale")


    def test_correction_plan_requires_current_sync_review_and_does_not_mutate_assets(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(services, "DB", database):
                services.init_platform()
                now = time.time()
                payload = {"plan_id": "plan-2", "shot": {"shot_id": "shot-1", "duration_seconds": 4},
                           "assembly_sequence": [{"shot_id": "shot-1"}]}
                result = {"shot_id": "shot-1", "video_url": "/media/shot.mp4", "duration_seconds": 4}
                asset = {"id": "dialogue-1", "url": "/media/dialogue.mp3", "character": "Maya", "start": 3, "duration": 2}
                with services.db() as conn:
                    conn.execute(
                        "INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        ("job-2", "user-2", "orchestrator_shot", json.dumps(payload), "succeeded", 1, now, now, None, json.dumps(result), None),
                    )
                    conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                                 ("dialogue-1", "user-2", "plan-2", "dialogue", json.dumps(asset), now))
                user = {"id": "user-2"}
                with self.assertRaises(HTTPException):
                    services.create_audio_visual_correction_plan("plan-2", user)
                services.create_audio_visual_sync_review("plan-2", services.AudioVisualSyncRequest(), user)
                plan = services.create_audio_visual_correction_plan("plan-2", user)
                self.assertGreaterEqual(plan["action_count"], 1)
                self.assertEqual(plan["source_review_status"], "awaiting_human_approval")
                self.assertTrue(all(not item["automatically_applied"] for item in plan["actions"]))
                with services.db() as conn:
                    saved = json.loads(conn.execute("SELECT asset_json FROM plan_audio_assets WHERE id='dialogue-1'").fetchone()[0])
                self.assertEqual(saved["start"], 3)
                with services.db() as conn:
                    asset["start"] = 0
                    conn.execute("UPDATE plan_audio_assets SET asset_json=? WHERE id='dialogue-1'", (json.dumps(asset),))
                with self.assertRaises(HTTPException) as error:
                    services.create_audio_visual_correction_plan("plan-2", user)
                self.assertEqual(error.exception.status_code, 409)


    def test_visual_lip_sync_is_account_scoped_and_maps_words_to_shot_time(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(services, "DB", database):
                services.init_platform()
                now = time.time()
                payload = {"plan_id": "plan-lip", "shot": {"shot_id": "shot-1", "duration_seconds": 4},
                           "assembly_sequence": [{"shot_id": "shot-1"}]}
                result = {"shot_id": "shot-1", "video_url": "/media/shot.mp4", "duration_seconds": 4}
                asset = {"id": "dialogue-lip", "url": "/media/dialogue.mp3", "character": "Maya", "start": 1, "duration": 2}
                acting = {"dialogue_asset_id": "dialogue-lip", "aligned_words": [{"word": "hello", "start": .2, "end": .8}]}
                with services.db() as conn:
                    conn.execute(
                        "INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        ("job-lip", "user-lip", "orchestrator_shot", json.dumps(payload), "succeeded", 1, now, now, None, json.dumps(result), None),
                    )
                    conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                                 ("dialogue-lip", "user-lip", "plan-lip", "dialogue", json.dumps(asset), now))
                    conn.execute("INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                                 ("acting-lip", "user-lip", "plan-lip", json.dumps(acting), now))
                expected = {"format": "hifield_visual_lip_sync_v1", "shot_id": "shot-1", "status": "review_required", "score": 82}
                with patch.object(services, "analyze_lip_sync_video", return_value=expected) as analyzer:
                    report = services.verify_visual_lip_sync(
                        "plan-lip", "shot-1", services.VisualLipSyncRequest(dialogue_asset_id="dialogue-lip"),
                        {"id": "user-lip"})
                self.assertEqual(report["dialogue_asset_id"], "dialogue-lip")
                self.assertEqual(report["character"], "Maya")
                self.assertEqual(analyzer.call_args.args[2][0]["start"], 1.2)
                with self.assertRaises(HTTPException) as error:
                    services.verify_visual_lip_sync(
                        "plan-lip", "shot-1", services.VisualLipSyncRequest(dialogue_asset_id="dialogue-lip"),
                        {"id": "another-user"})
                self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
