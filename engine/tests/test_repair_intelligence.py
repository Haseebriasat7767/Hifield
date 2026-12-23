import unittest

from app.repair_intelligence import build_repair_tasks


class RepairIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.jobs = [
            {"id": "job-a", "payload": {"shot": {"shot_id": "shot-a", "order": 1, "description": "A detective enters a rainy station."}},
             "result": {"video_url": "/media/a.mp4", "duration_seconds": 8}},
            {"id": "job-b", "payload": {"shot": {"shot_id": "shot-b", "order": 2, "description": "The detective approaches the desk."}},
             "result": {"video_url": "/media/b.mp4", "duration_seconds": 10}},
        ]

    def test_builds_repair_brief_with_identity_and_neighbor_context(self):
        report = {"shots": [{
            "shot_id": "shot-b", "metadata": {"duration_seconds": 10},
            "findings": [{"severity": "warning", "code": "possible_blur",
                          "message": "Low edge detail.", "recommendation": "Regenerate with sharper detail."}],
            "semantic_review": {"status": "completed", "findings": [
                {"severity": "warning", "category": "prop", "description": "Badge changes shape.",
                 "recommendation": "Keep badge geometry stable.", "frame_index": 2}
            ]},
        }]}
        refs = [{"name": "Detective", "entity_type": "character", "reference_image_url": "/media/detective.png"}]
        result = build_repair_tasks("plan-1", self.jobs, report, refs)
        self.assertEqual(result["tasks_created"], 2)
        first = result["tasks"][0]
        self.assertEqual(first["shot_id"], "shot-b")
        self.assertEqual(first["neighbor_context"]["previous"]["shot_id"], "shot-a")
        self.assertEqual(first["canonical_references"][0]["name"], "Detective")
        self.assertIn("Canonical identity references: Detective", first["repair_prompt"])
        self.assertFalse(first["generation_submitted"])
        semantic = result["tasks"][1]
        self.assertEqual(semantic["target_timestamp_seconds"], 8.0)
        self.assertEqual(semantic["finding"]["source"], "semantic")

    def test_ignores_info_and_unavailable_semantic_review(self):
        report = {"shots": [{
            "shot_id": "shot-a",
            "findings": [{"severity": "info", "code": "no_source_audio"}],
            "semantic_review": {"status": "unavailable", "findings": []},
        }]}
        result = build_repair_tasks("plan-1", self.jobs, report, [])
        self.assertEqual(result["tasks"], [])


if __name__ == "__main__":
    unittest.main()
