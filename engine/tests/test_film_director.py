import unittest

from app.film_director import build_director_report


class FilmDirectorTests(unittest.TestCase):
    def setUp(self):
        sequence = [{"shot_id": "s1"}, {"shot_id": "s2"}, {"shot_id": "s3"}]
        self.rows = [
            {"id": "j1", "status": "succeeded", "payload": {"plan_id": "p1", "assembly_sequence": sequence,
             "shot": {"shot_id": "s1", "duration_seconds": 4, "scene_id": "one", "shot_size": "medium",
                      "camera_angle": "eye-level", "action": "A character enters", "transition_out": "cut"}},
             "result": {"shot_id": "s1", "video_url": "/media/1.mp4", "duration_seconds": 4}},
            {"id": "j2", "status": "succeeded", "payload": {"plan_id": "p1", "assembly_sequence": sequence,
             "shot": {"shot_id": "s2", "duration_seconds": 20, "scene_id": "two", "shot_size": "medium",
                      "camera_angle": "eye-level", "action": "The character waits", "dialogue_sync": "Hello"}},
             "result": {"shot_id": "s2", "video_url": "/media/2.mp4", "duration_seconds": 20}},
            {"id": "j3", "status": "succeeded", "payload": {"plan_id": "p1", "assembly_sequence": sequence,
             "shot": {"shot_id": "s3", "duration_seconds": 1, "scene_id": "two", "shot_size": "close-up",
                      "camera_angle": "low-angle", "action": "A door opens"}},
             "result": {"shot_id": "s3", "video_url": "/media/3.mp4", "duration_seconds": 1}},
        ]

    def test_director_report_follows_editorial_order_and_flags_pacing(self):
        report = build_director_report("p1", self.rows)
        self.assertEqual([shot["shot_id"] for shot in report["shot_sequence"]], ["s1", "s2", "s3"])
        categories = [finding["category"] for finding in report["findings"]]
        self.assertIn("pacing", categories)
        self.assertIn("visual_rhythm", categories)
        self.assertIn("transitions", categories)
        self.assertIn("audio", categories)
        self.assertGreater(report["film_runtime_seconds"], 0)
        self.assertEqual(report["status"], "awaiting_human_approval")

    def test_quality_and_continuity_findings_are_included(self):
        quality = {"shots": [{"shot_id": "s1", "findings": [{"severity": "critical", "code": "black_frame",
                    "message": "Black frame", "recommendation": "Repair frame."}]}]}
        continuity = {"shots": [{"shot_id": "s2", "status": "needs_review", "summary": "Identity unclear"}]}
        report = build_director_report("p1", self.rows, quality, continuity, [{"url": "/media/dialogue.mp3"}])
        self.assertTrue(any(x["category"] == "picture_quality" for x in report["findings"]))
        self.assertTrue(any(x["category"] == "continuity" for x in report["findings"]))
        self.assertEqual(report["critical_findings"], 1)

    def test_incomplete_plan_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "All planned shots"):
            build_director_report("p1", [dict(self.rows[0], status="running", result=None)])


if __name__ == "__main__":
    unittest.main()
