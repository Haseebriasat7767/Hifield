import unittest

from app.release_readiness import build_release_readiness


class ReleaseReadinessTests(unittest.TestCase):
    def setUp(self):
        self.production = {"expected_shots": 4, "completed_shots": 4, "ready": True,
                           "missing_shots": [], "failed_shots": [], "identity_references": 2,
                           "dialogue_assets": 4}
        self.manifest = [{"shot_id": "s1", "video_url": "/media/s1.mp4"}]
        self.reviews = {
            "continuity": {"status": "approved", "source_manifest": self.manifest},
            "technical_quality": {"status": "approved", "source_manifest": self.manifest},
            "director": {"status": "approved", "source_manifest": self.manifest},
            "audio_visual_sync": {"status": "approved", "source_manifest": self.manifest},
        }

    def test_all_current_human_gates_allow_export(self):
        report = build_release_readiness("p1", self.production, self.reviews, self.manifest)
        self.assertTrue(report["ready_for_export"])
        self.assertEqual(report["status"], "ready_for_export")
        self.assertEqual(report["blocker_count"], 0)

    def test_stale_approval_blocks_export(self):
        reviews = dict(self.reviews)
        reviews["continuity"] = {"status": "approved", "source_manifest": [{"shot_id": "old"}]}
        report = build_release_readiness("p1", self.production, reviews, self.manifest)
        self.assertFalse(report["ready_for_export"])
        self.assertEqual(report["gates"]["continuity"]["status"], "stale")

    def test_missing_approval_blocks_export(self):
        reviews = dict(self.reviews)
        reviews["technical_quality"] = None
        report = build_release_readiness("p1", self.production, reviews, self.manifest)
        self.assertFalse(report["ready_for_export"])
        self.assertIn("technical_quality_not_run", [x["code"] for x in report["blockers"]])

    def test_incomplete_shots_block_even_if_reviews_approved(self):
        production = dict(self.production, completed_shots=3, ready=False, missing_shots=["s4"])
        report = build_release_readiness("p1", production, self.reviews, self.manifest)
        self.assertFalse(report["ready_for_export"])
        self.assertEqual(report["stages"][1]["status"], "in_progress")

    def test_advisory_reviews_warn_but_do_not_block(self):
        reviews = dict(self.reviews)
        reviews["story_intelligence"] = {"status": "awaiting_human_approval", "source_manifest": self.manifest}
        report = build_release_readiness("p1", self.production, reviews, self.manifest)
        self.assertTrue(report["ready_for_export"])
        self.assertEqual(report["warning_count"], 1)

    def test_identity_reference_requirement_is_explicit(self):
        production = dict(self.production, identity_references=0)
        report = build_release_readiness("p1", production, self.reviews, self.manifest)
        self.assertFalse(report["ready_for_export"])
        self.assertIn("identity_references_missing", [x["code"] for x in report["blockers"]])


    def test_approval_is_not_current_when_manifest_cannot_be_checked(self):
        report = build_release_readiness("p1", self.production, self.reviews, None)
        self.assertFalse(report["ready_for_export"])
        self.assertEqual(report["gates"]["continuity"]["status"], "stale")


if __name__ == "__main__":
    unittest.main()
