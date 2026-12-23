import unittest

from app.audio_visual_correction import build_sync_correction_plan


class AudioVisualCorrectionTests(unittest.TestCase):
    def setUp(self):
        self.report = {
            "format": "hifield_audio_visual_sync_v1",
            "plan_id": "plan-1",
            "review_id": "review-1",
            "duration_seconds": 10,
            "audio_timeline": [
                {"asset_id": "dialogue-1", "kind": "dialogue", "start_seconds": 8,
                 "end_seconds": 12, "duration_seconds": 4, "picture_coverage": 0.5,
                 "acting_track": {"duration_seconds": 3.5}},
                {"asset_id": "dialogue-2", "kind": "dialogue", "start_seconds": 1,
                 "end_seconds": 3, "duration_seconds": 2, "picture_coverage": 1,
                 "acting_track": {"duration_seconds": 2.4}},
            ],
            "issues": [
                {"code": "dialogue_outside_picture", "asset_id": "dialogue-1",
                 "detail": "Dialogue extends beyond picture."},
                {"code": "acting_duration_drift", "asset_id": "dialogue-2",
                 "detail": "Acting is too long."},
                {"code": "missing_acting_track", "asset_id": "dialogue-1"},
                {"code": "same_character_dialogue_overlap", "asset_id": "dialogue-2",
                 "related_asset_id": "dialogue-3"},
                {"code": "speech_timing_exceeds_audio", "asset_id": "dialogue-1"},
                {"code": "incomplete_picture", "shot_id": "shot-4"},
            ],
        }

    def test_builds_targeted_non_mutating_corrections(self):
        original = repr(self.report)
        plan = build_sync_correction_plan(self.report)
        self.assertEqual(plan["format"], "hifield_audio_visual_correction_plan_v1")
        self.assertEqual(plan["plan_id"], "plan-1")
        codes = {action["code"] for action in plan["actions"]}
        self.assertIn("dialogue_outside_picture", codes)
        self.assertIn("missing_acting_track", codes)
        self.assertIn("acting_duration_drift", codes)
        self.assertIn("same_character_dialogue_overlap", codes)
        self.assertIn("speech_timing_exceeds_audio", codes)
        self.assertIn("incomplete_picture", codes)
        self.assertEqual(repr(self.report), original)
        self.assertTrue(all(action["requires_human_approval"] for action in plan["actions"]))
        self.assertTrue(all(not action["automatically_applied"] for action in plan["actions"]))

    def test_trim_proposal_is_bounded_to_picture_end(self):
        plan = build_sync_correction_plan(self.report)
        action = next(x for x in plan["actions"] if x["code"] == "dialogue_outside_picture")
        self.assertEqual(action["details"]["suggested_duration_seconds"], 2)
        self.assertEqual(action["details"]["estimated_trim_seconds"], 2)

    def test_empty_issue_report_is_valid(self):
        report = {**self.report, "issues": []}
        plan = build_sync_correction_plan(report)
        self.assertEqual(plan["action_count"], 0)
        self.assertEqual(plan["status"], "no_corrections_suggested")

    def test_rejects_invalid_or_empty_report(self):
        with self.assertRaises(ValueError):
            build_sync_correction_plan({})
        with self.assertRaises(ValueError):
            build_sync_correction_plan({**self.report, "duration_seconds": 0})


if __name__ == "__main__":
    unittest.main()
