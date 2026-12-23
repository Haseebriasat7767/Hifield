import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from app import platform_services
from app.audio_alignment import AudioAlignmentError
from app.platform_services import (
    DialogueCorrectionApproval,
    DialogueCorrectionRequest,
    approve_plan_dialogue_correction,
    create_plan_dialogue_correction,
)


class DialogueCorrectionApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "platform.sqlite3"
        self.patch_db = patch.object(platform_services, "DB", self.database)
        self.patch_db.start()
        platform_services.init_platform()
        with sqlite3.connect(self.database) as conn:
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("job-1", "user-1", "orchestrator_shot",
                 json.dumps({"plan_id": "plan-1", "shot": {"shot_id": "shot-1"}}),
                 "succeeded", 1, 1),
            )
            original = {
                "id": "old-take", "url": "/media/audio/" + "a" * 32 + ".mp3",
                "character": "Maya", "text": "Wrong words.", "voice": "alloy",
                "start": 4.0, "duration": 1.8, "volume": 100,
            }
            conn.execute(
                "INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                ("old-take", "user-1", "plan-1", "dialogue", json.dumps(original), 1),
            )
        self.user = {"id": "user-1"}

    def tearDown(self):
        self.patch_db.stop()
        self.temp.cleanup()

    def test_new_take_stays_pending_until_approval_and_archives_original(self):
        generated = {
            "id": "b" * 32, "url": "/media/audio/" + "b" * 32 + ".mp3",
            "provider": "test", "model": "voice", "duration_seconds": 1.6,
        }
        animation = {
            "format": "hifield_audio_aligned_facial_animation_v1",
            "animation_id": "animation-1", "duration_seconds": 1.5, "fps": 24,
            "keyframe_count": 37, "aligned_words": [{"word": "Found", "start": 0, "end": .4}],
            "timing_method": "audio_word_timestamps_with_estimated_intra_word_visemes",
            "keyframes": [],
        }
        with patch("app.audio.generate_speech", return_value=generated), patch(
            "app.audio_alignment.build_audio_aligned_animation", return_value=animation
        ):
            result = create_plan_dialogue_correction(
                "plan-1",
                DialogueCorrectionRequest(
                    text="I found the letter.", character="Maya", voice="alloy",
                    replaces_asset_id="old-take", emotion="fearful", delivery="restrained",
                ),
                self.user,
            )
        candidate = result["candidate"]
        self.assertEqual(candidate["status"], "pending_approval")
        self.assertEqual(candidate["start"], 4.0)
        with sqlite3.connect(self.database) as conn:
            rows = dict(conn.execute("SELECT id,kind FROM plan_audio_assets"))
            self.assertEqual(rows["old-take"], "dialogue")
            self.assertEqual(rows[candidate["id"]], "dialogue_candidate")
            self.assertIsNotNone(conn.execute(
                "SELECT id FROM plan_dialogue_animations WHERE id=?", (candidate["id"],)
            ).fetchone())
        approved = approve_plan_dialogue_correction(
            "plan-1", candidate["id"],
            DialogueCorrectionApproval(note="Corrected wording and delivery approved."),
            self.user,
        )
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(approved["original_backup_id"], "old-take")
        with sqlite3.connect(self.database) as conn:
            rows = dict(conn.execute("SELECT id,kind FROM plan_audio_assets"))
        self.assertEqual(rows["old-take"], "dialogue_backup")
        self.assertEqual(rows[candidate["id"]], "dialogue")

    def test_unaligned_take_requires_explicit_acknowledgement(self):
        generated = {
            "id": "c" * 32, "url": "/media/audio/" + "c" * 32 + ".mp3",
            "provider": "test", "model": "voice", "duration_seconds": 1.0,
        }
        with patch("app.audio.generate_speech", return_value=generated), patch(
            "app.audio_alignment.build_audio_aligned_animation",
            side_effect=AudioAlignmentError("transcription unavailable"),
        ):
            result = create_plan_dialogue_correction(
                "plan-1", DialogueCorrectionRequest(text="New line.", character="Maya"), self.user
            )
        candidate = result["candidate"]
        self.assertEqual(candidate["lip_sync"]["status"], "unavailable")
        with self.assertRaises(HTTPException) as error:
            approve_plan_dialogue_correction(
                "plan-1", candidate["id"],
                DialogueCorrectionApproval(note="Approve without automatic sync."),
                self.user,
            )
        self.assertEqual(error.exception.status_code, 409)
        approved = approve_plan_dialogue_correction(
            "plan-1", candidate["id"],
            DialogueCorrectionApproval(note="Approve manually reviewed audio.", acknowledge_unsynced=True),
            self.user,
        )
        self.assertEqual(approved["status"], "approved")


if __name__ == "__main__":
    unittest.main()
