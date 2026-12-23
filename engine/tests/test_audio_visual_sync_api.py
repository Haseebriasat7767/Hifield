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



    def test_visual_lip_sync_retiming_requires_fresh_sources_and_approval(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(services, "DB", database):
                services.init_platform()
                now = time.time()
                payload = {"plan_id": "plan-retime", "shot": {"shot_id": "shot-1", "duration_seconds": 4},
                           "assembly_sequence": [{"shot_id": "shot-1"}]}
                result = {"shot_id": "shot-1", "video_url": "/media/shot.mp4", "duration_seconds": 4}
                asset = {"id": "dialogue-retime", "url": "/media/dialogue.mp3", "character": "Maya", "start": 1, "duration": 2}
                acting = {"format": "hifield_audio_driven_acting_v1", "acting_id": "acting-retime",
                          "dialogue_asset_id": "dialogue-retime", "duration_seconds": 2, "fps": 24,
                          "aligned_words": [{"word": "hello", "start": .2, "end": .8}],
                          "phoneme_timeline": {"phonemes": [{"phone": "h", "start": .2, "end": .4}], "phoneme_count": 1},
                          "facial_performance": {"keyframes": [{"frame": 5, "time_seconds": .2}],
                                                 "keyframe_count": 1, "beats": []},
                          "keyframes": [{"frame": 5, "time_seconds": .2, "facial_channels": {"jaw_open": .4}}],
                          "keyframe_count": 1}
                with services.db() as conn:
                    conn.execute(
                        "INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        ("job-retime", "user-retime", "orchestrator_shot", json.dumps(payload), "succeeded", 1, now, now, None, json.dumps(result), None),
                    )
                    conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                                 ("dialogue-retime", "user-retime", "plan-retime", "dialogue", json.dumps(asset), now))
                    conn.execute("INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                                 ("acting-retime", "user-retime", "plan-retime", json.dumps(acting), now))
                user = {"id": "user-retime"}
                vision = {"format": "hifield_visual_lip_sync_v1", "shot_id": "shot-1", "status": "review_required",
                          "score": 35, "face_visible_samples": 8, "closed_mouth_during_speech_ratio": .8}
                with patch.object(services, "analyze_lip_sync_video", return_value=vision):
                    verified = services.verify_visual_lip_sync(
                        "plan-retime", "shot-1",
                        services.VisualLipSyncRequest(dialogue_asset_id="dialogue-retime"), user)
                self.assertTrue(verified["report_id"])
                correction = services.create_visual_lip_sync_correction(
                    "plan-retime", "shot-1",
                    services.LipSyncCorrectionRequest(dialogue_asset_id="dialogue-retime", manual_offset_seconds=.25), user)
                self.assertEqual(correction["status"], "preview_ready")
                self.assertEqual(correction["preview_acting_track"]["aligned_words"][0]["start"], .45)
                with services.db() as conn:
                    original = json.loads(conn.execute("SELECT acting_json FROM plan_dialogue_acting WHERE id='acting-retime'").fetchone()[0])
                self.assertEqual(original["aligned_words"][0]["start"], .2)
                approved = services.approve_visual_lip_sync_correction(
                    "plan-retime", correction["correction_id"],
                    services.LipSyncCorrectionApproval(note="Reviewed retiming preview"), user)
                self.assertEqual(approved["status"], "approved")
                self.assertEqual(approved["acting_track"]["retiming"]["offset_seconds"], .25)
                with services.db() as conn:
                    count = conn.execute("SELECT COUNT(*) FROM plan_dialogue_acting WHERE user_id='user-retime'").fetchone()[0]
                self.assertEqual(count, 2)

    def test_visual_lip_sync_correction_rejects_stale_source(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(services, "DB", database):
                services.init_platform()
                now = time.time()
                payload = {"plan_id": "plan-stale", "shot": {"shot_id": "shot-1", "duration_seconds": 4}}
                result = {"video_url": "/media/shot.mp4"}
                asset = {"url": "/media/dialogue.mp3", "character": "Maya", "start": 0, "duration": 2}
                acting = {"format": "hifield_audio_driven_acting_v1", "acting_id": "acting-stale",
                          "dialogue_asset_id": "dialogue-stale", "duration_seconds": 2, "fps": 24,
                          "aligned_words": [{"word": "hi", "start": .1, "end": .4}], "keyframes": [],
                          "phoneme_timeline": {"phonemes": []}, "facial_performance": {"keyframes": [], "beats": []}}
                with services.db() as conn:
                    conn.execute("INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at,lease_until,result,error) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                                 ("job-stale", "user-stale", "orchestrator_shot", json.dumps(payload), "succeeded", 1, now, now, None, json.dumps(result), None))
                    conn.execute("INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                                 ("dialogue-stale", "user-stale", "plan-stale", "dialogue", json.dumps(asset), now))
                    conn.execute("INSERT INTO plan_dialogue_acting(id,user_id,plan_id,acting_json,created_at) VALUES(?,?,?,?,?)",
                                 ("acting-stale", "user-stale", "plan-stale", json.dumps(acting), now))
                user = {"id": "user-stale"}
                with patch.object(services, "analyze_lip_sync_video", return_value={"format": "hifield_visual_lip_sync_v1", "status": "review_required", "score": 80, "face_visible_samples": 4}):
                    verified = services.verify_visual_lip_sync("plan-stale", "shot-1",
                        services.VisualLipSyncRequest(dialogue_asset_id="dialogue-stale"), user)
                with services.db() as conn:
                    asset["start"] = .5
                    conn.execute("UPDATE plan_audio_assets SET asset_json=? WHERE id='dialogue-stale'", (json.dumps(asset),))
                with self.assertRaises(HTTPException) as error:
                    services.create_visual_lip_sync_correction("plan-stale", "shot-1",
                        services.LipSyncCorrectionRequest(dialogue_asset_id="dialogue-stale", manual_offset_seconds=.1), user)
                self.assertEqual(error.exception.status_code, 409)


if __name__ == "__main__":
    unittest.main()
