import unittest

from app.repair_intelligence import build_repair_tasks, build_script_repair_tasks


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

    def test_script_fidelity_findings_become_review_gated_repair_tasks(self):
        report = {
            "review_id": "review-1",
            "status": "awaiting_human_script_review",
            "shot_verifications": [{
                "shot_id": "shot-b",
                "script_requirements": {
                    "required_actions": ["The detective opens the evidence locker."],
                    "required_characters": ["Detective"],
                    "character_intentions": {"Detective": "Suspicious but calm"},
                },
                "visual_verification": {"uncertainty": "The locker door is partly occluded."},
            }],
            "targeted_replacement_shots": [{
                "shot_id": "shot-b", "scene_id": "scene-1", "priority": "high",
                "reason": "The required locker-opening action is not evident.",
                "replacement_direction": "Create a focused insert showing the detective opening the evidence locker.",
            }],
            "findings": [{"code": "dialogue_deviation", "shot_id": "shot-b"}],
        }
        refs = [{"name": "Detective", "entity_type": "character",
                 "reference_image_url": "/media/detective.png"}]
        result = build_script_repair_tasks("plan-1", self.jobs, report, refs)
        self.assertEqual(result["tasks_created"], 1)
        task = result["tasks"][0]
        self.assertEqual(task["shot_id"], "shot-b")
        self.assertEqual(task["finding"]["source"], "script_fidelity")
        self.assertEqual(task["script_verification_id"], "review-1")
        self.assertIn("focused insert", task["repair_prompt"])
        self.assertIn("opens the evidence locker", task["repair_prompt"])
        self.assertEqual(task["neighbor_context"]["previous"]["shot_id"], "shot-a")
        self.assertFalse(task["generation_submitted"])
        self.assertEqual(len(result["excluded_dialogue_findings"]), 1)

    def test_script_repair_excludes_dialogue_only_mismatches(self):
        report = {
            "status": "awaiting_human_script_review",
            "targeted_replacement_shots": [],
            "findings": [{"code": "dialogue_deviation", "shot_id": "shot-a"}],
        }
        result = build_script_repair_tasks("plan-1", self.jobs, report, [])
        self.assertEqual(result["tasks_created"], 0)
        self.assertEqual(len(result["excluded_dialogue_findings"]), 1)

    def test_script_repair_rejects_stale_report(self):
        with self.assertRaises(ValueError):
            build_script_repair_tasks("plan-1", self.jobs, {"status": "stale"}, [])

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
