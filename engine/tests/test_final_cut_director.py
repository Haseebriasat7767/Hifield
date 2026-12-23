import unittest

from app.final_cut_director import build_final_cut_report


class FinalCutDirectorTests(unittest.TestCase):
    def test_dialogue_overlap_and_scene_beats_are_reported(self):
        report = build_final_cut_report({
            "shot_sequence": [
                {"shot_id": "a", "scene_id": "arrival", "duration_seconds": 5, "action": "A character enters"},
                {"shot_id": "b", "scene_id": "arrival", "duration_seconds": 14, "action": "A character reacts and listens"},
                {"shot_id": "c", "scene_id": "reveal", "duration_seconds": 0.7, "action": "A door opens"},
            ]
        }, [{"id": "dlg1", "kind": "dialogue", "start": 6, "duration": 3}])
        self.assertEqual(report["scenes_reviewed"], 2)
        self.assertEqual(report["shot_decisions"][0]["beat"], "movement")
        self.assertEqual(report["shot_decisions"][1]["editorial_decision"], "review_trim")
        self.assertEqual(report["shot_decisions"][1]["dialogue_overlaps"][0]["asset_id"], "dlg1")
        self.assertEqual(report["shot_decisions"][2]["editorial_decision"], "review_extend")

    def test_empty_sequence_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "completed director"):
            build_final_cut_report({"shot_sequence": []})


if __name__ == "__main__":
    unittest.main()
