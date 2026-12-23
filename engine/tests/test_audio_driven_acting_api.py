import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from pydantic import ValidationError

from app import platform_services
from app.platform_services import ActingPerformanceRequest, create_plan_dialogue_acting, get_plan_dialogue_acting


class AudioDrivenActingApiTests(unittest.TestCase):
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
            asset = {"id": "take-1", "url": "/media/audio/" + "a" * 32 + ".mp3",
                     "character": "Maya", "emotion": "fearful", "delivery": "urgent"}
            conn.execute(
                "INSERT INTO plan_audio_assets(id,user_id,plan_id,kind,asset_json,created_at) VALUES(?,?,?,?,?,?)",
                ("take-1", "user-1", "plan-1", "dialogue_candidate", json.dumps(asset), 1),
            )
        self.user = {"id": "user-1"}

    def tearDown(self):
        self.patch_db.stop()
        self.temp.cleanup()

    def test_generate_and_retrieve_unified_acting_for_owned_take(self):
        acting = {
            "format": "hifield_audio_driven_acting_v1", "acting_id": "acting-1",
            "character_name": "Maya", "duration_seconds": 2.0, "fps": 24,
            "keyframe_count": 48, "aligned_words": [{"word": "Look", "start": 0, "end": .4}],
            "channel_groups": {"facial": ["jaw_open"], "body_and_gaze": ["gaze_x", "head_pitch"]},
            "vocal_features": {"peak_energy": .9}, "performance_style": "emphatic",
            "phoneme_timeline": {"phoneme_count": 3, "method": "test_ipa"},
        }
        with patch("app.acting_engine.build_audio_driven_acting", return_value=acting) as build:
            result = create_plan_dialogue_acting(
                "plan-1", "take-1", ActingPerformanceRequest(fps=24), self.user
            )
        self.assertEqual(result["acting_id"], "acting-1")
        self.assertEqual(result["facial_channels"], 1)
        self.assertEqual(result["body_gaze_channels"], 2)
        self.assertEqual(result["phoneme_count"], 3)
        self.assertEqual(result["phoneme_method"], "test_ipa")
        self.assertEqual(build.call_args.args[:3], ("plan-1", "Maya", "/media/audio/" + "a" * 32 + ".mp3"))
        self.assertEqual(build.call_args.kwargs["emotion"], "fearful")
        self.assertEqual(build.call_args.kwargs["delivery"], "urgent")
        self.assertEqual(build.call_args.kwargs["emotion_beats"], [])
        self.assertEqual(build.call_args.kwargs["character_profile"], {})
        loaded = get_plan_dialogue_acting("plan-1", "acting-1", self.user)
        self.assertEqual(loaded["format"], "hifield_audio_driven_acting_v1")
        loaded_by_asset = get_plan_dialogue_acting("plan-1", "take-1", self.user)
        self.assertEqual(loaded_by_asset["acting_id"], "acting-1")


    def test_acting_request_accepts_bounded_authored_emotion_beats(self):
        request = ActingPerformanceRequest(emotion_beats=[
            {"start_seconds": 0.2, "end_seconds": 1.0, "emotion": "disgusted",
             "intensity": 0.8, "gaze_x": -0.2}
        ])
        self.assertEqual(len(request.emotion_beats), 1)
        with self.assertRaises(ValidationError):
            ActingPerformanceRequest(emotion_beats=[{}] * 41)

    def test_rejects_another_users_dialogue_asset(self):
        with self.assertRaises(platform_services.HTTPException) as error:
            create_plan_dialogue_acting("plan-1", "foreign-take", ActingPerformanceRequest(), self.user)
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
