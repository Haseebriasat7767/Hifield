import copy
import unittest

from app.lip_sync_correction import build_lip_sync_correction_plan, build_retimed_acting_candidate


def acting():
    return {
        "format": "hifield_audio_driven_acting_v1", "acting_id": "acting-1",
        "dialogue_asset_id": "audio-1", "duration_seconds": 3.0, "fps": 24,
        "aligned_words": [{"word": "hello", "start": 0.5, "end": 1.0}],
        "phoneme_timeline": {"phonemes": [{"phone": "h", "start": 0.5, "end": 0.7}], "phoneme_count": 1},
        "facial_performance": {"keyframes": [{"frame": 12, "time_seconds": 0.5}], "keyframe_count": 1,
                               "beats": [{"start_seconds": 0.5, "end_seconds": 1.0}]},
        "keyframes": [{"frame": 12, "time_seconds": 0.5, "facial_channels": {"jaw_open": 0.5}}],
        "keyframe_count": 1,
    }


def report():
    return {"format": "hifield_visual_lip_sync_v1", "shot_id": "shot-1",
            "dialogue_asset_id": "audio-1", "video_job_id": "job-1",
            "status": "review_required", "score": 35, "face_visible_samples": 8,
            "closed_mouth_during_speech_ratio": 0.8}


class LipSyncCorrectionTests(unittest.TestCase):
    def test_human_offset_creates_separate_shifted_candidate(self):
        source = acting()
        original = copy.deepcopy(source)
        candidate = build_retimed_acting_candidate(source, 0.25)
        self.assertEqual(source, original)
        self.assertEqual(candidate["aligned_words"][0]["start"], 0.75)
        self.assertEqual(candidate["phoneme_timeline"]["phonemes"][0]["start"], 0.75)
        self.assertEqual(candidate["keyframes"][0]["time_seconds"], 0.75)
        self.assertEqual(candidate["facial_performance"]["beats"][0]["start_seconds"], 0.75)
        self.assertNotEqual(candidate["acting_id"], source["acting_id"])

    def test_negative_offset_clamps_timeline_at_zero(self):
        candidate = build_retimed_acting_candidate(acting(), -1.0)
        self.assertEqual(candidate["aligned_words"], [])
        self.assertEqual(candidate["keyframes"], [])

    def test_offset_bounds_are_enforced(self):
        with self.assertRaises(ValueError):
            build_retimed_acting_candidate(acting(), 1.6)

    def test_requires_saved_word_timing_and_acting_keyframes(self):
        incomplete = {**acting(), "aligned_words": []}
        with self.assertRaises(ValueError):
            build_lip_sync_correction_plan(report(), incomplete)

    def test_report_requires_matching_dialogue_asset(self):
        with self.assertRaises(ValueError):
            build_lip_sync_correction_plan({**report(), "dialogue_asset_id": "other"}, acting())

    def test_low_mouth_activity_recommends_facial_rebuild_and_no_offset_guess(self):
        plan = build_lip_sync_correction_plan(report(), acting())
        names = [item["action"] for item in plan["actions"]]
        self.assertIn("rebuild_facial_track_review", names)
        self.assertIn("director_confirmed_retime", names)
        self.assertIsNone(plan["preview_acting_track"])

    def test_insufficient_face_evidence_recommends_shot_review(self):
        plan = build_lip_sync_correction_plan({**report(), "status": "insufficient_evidence", "face_visible_samples": 1}, acting(), 0.2)
        self.assertEqual(plan["actions"][0]["action"], "replacement_shot_review")
        self.assertIsNone(plan["preview_acting_track"])

    def test_manual_offset_is_recorded_in_preview(self):
        plan = build_lip_sync_correction_plan(report(), acting(), -0.1)
        self.assertEqual(plan["status"], "preview_ready")
        self.assertEqual(plan["preview_acting_track"]["retiming"]["offset_seconds"], -0.1)


if __name__ == "__main__":
    unittest.main()
