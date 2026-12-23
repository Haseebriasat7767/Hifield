import unittest

from app.character_reconstruction import build_reconstruction_brief, reconstruction_capabilities


class CharacterReconstructionTests(unittest.TestCase):
    def test_builds_brief_and_scores_multi_view_coverage(self):
        report = build_reconstruction_brief(
            "Maya",
            [
                {"image_url": "https://cdn.example/front.png", "view": "front"},
                {"image_url": "https://cdn.example/side.png", "view": "left"},
                {"image_url": "https://cdn.example/back.png", "view": "back"},
            ],
            {"stable_traits": {"hair": "short black curls", "coat": "red"}},
        )
        self.assertEqual(report["format"], "hifield_character_reconstruction_v1")
        self.assertEqual(report["status"], "brief_ready_not_reconstructed")
        self.assertEqual(report["view_coverage"]["confidence"], "moderate")
        self.assertEqual(report["identity_locks"]["hair"], "short black curls")
        self.assertTrue(report["reconstruction_requirements"]["generate_humanoid_rig"])

    def test_single_view_warns_about_missing_geometry(self):
        report = build_reconstruction_brief("Maya", [{"url": "/media/front.png", "view": "front"}])
        self.assertEqual(report["view_coverage"]["confidence"], "low")
        self.assertIn("back", report["recommended_additional_views"])

    def test_rejects_non_https_remote_reference(self):
        with self.assertRaises(ValueError):
            build_reconstruction_brief("Maya", [{"url": "http://example.com/a.png"}])

    def test_rejects_unsupported_view_and_target(self):
        with self.assertRaises(ValueError):
            build_reconstruction_brief("Maya", [{"url": "/media/a.png", "view": "underside"}])
        with self.assertRaises(ValueError):
            build_reconstruction_brief("Maya", [{"url": "/media/a.png"}], target="fbx")

    def test_deduplicates_reference_view_pairs(self):
        report = build_reconstruction_brief("Maya", [
            {"url": "/media/a.png", "view": "front"},
            {"url": "/media/a.png", "view": "front"},
        ])
        self.assertEqual(report["reference_count"], 1)

    def test_capability_report_is_honest(self):
        caps = reconstruction_capabilities()
        self.assertTrue(caps["brief_builder"])
        self.assertTrue(caps["neural_geometry_generation"])
        self.assertTrue(caps["meshy_image_to_3d_adapter"])
        self.assertTrue(caps["meshy_multi_image_to_3d_adapter"])
        self.assertTrue(caps["meshy_humanoid_rigging_adapter"])
        self.assertFalse(caps["production_skinning"])


if __name__ == "__main__":
    unittest.main()
