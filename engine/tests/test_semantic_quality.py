import unittest
from app.semantic_quality import normalize_semantic_result


class SemanticQualityTests(unittest.TestCase):
    def test_normalizes_advisory_findings_and_never_allows_blocking_severity(self):
        report = normalize_semantic_result({
            "scene_match": False,
            "confidence": 87.5,
            "summary": "A prop appears to change between sampled frames.",
            "composition_notes": ["Subject is close to the left edge."],
            "findings": [
                {"severity": "critical", "category": "anatomy", "description": "Possible malformed hand.",
                 "recommendation": "Inspect the original frame.", "frame_index": 8, "confidence": 91}
            ]
        })
        self.assertEqual(report["status"], "completed")
        self.assertFalse(report["blocking"])
        self.assertTrue(report["human_review_required"])
        self.assertEqual(report["findings"][0]["severity"], "info")
        self.assertEqual(report["findings"][0]["frame_index"], 2)
        self.assertEqual(report["confidence"], 87.5)

    def test_empty_or_invalid_findings_are_safe(self):
        report = normalize_semantic_result({"findings": ["bad", {"severity": "warning"}]})
        self.assertEqual(len(report["findings"]), 1)
        self.assertEqual(report["findings"][0]["severity"], "warning")
        self.assertEqual(report["scene_match"], None)


if __name__ == "__main__":
    unittest.main()
