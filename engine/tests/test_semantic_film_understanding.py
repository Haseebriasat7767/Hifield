import unittest
from app.semantic_film_understanding import build_film_semantic_report, rank_cinematic_shots, SAMPLE_FRACTIONS

class CinematicIntelligenceTests(unittest.TestCase):
    def test_empty_shots_rejected(self):
        with self.assertRaisesRegex(ValueError, "No completed shots"):
            build_film_semantic_report([])

    def test_shot_limit_enforced(self):
        with self.assertRaisesRegex(ValueError, "limited to 20"):
            build_film_semantic_report([{"shot_id": str(i)} for i in range(21)])

    def test_five_ordered_samples_are_configured(self):
        self.assertEqual(SAMPLE_FRACTIONS, (0.10, 0.30, 0.50, 0.70, 0.90))

    def test_best_shot_ranking_is_weighted_and_deterministic(self):
        ranked = rank_cinematic_shots([
            {"shot_id": "B", "status": "screened", "metadata_alignment": 90, "readability": 90,
             "composition_clarity": 90, "temporal_coherence": 90},
            {"shot_id": "A", "status": "screened", "metadata_alignment": 50, "readability": 50,
             "composition_clarity": 50, "temporal_coherence": 50},
            {"shot_id": "C", "status": "error"},
        ])
        self.assertEqual([x["shot_id"] for x in ranked], ["B", "A"])
        self.assertEqual(ranked[0]["cinematic_score"], 90)
        self.assertTrue(all(x["human_review_required"] for x in ranked))

    def test_scores_are_clamped(self):
        ranked = rank_cinematic_shots([{"shot_id": "X", "metadata_alignment": 140,
            "readability": -10, "composition_clarity": 50, "temporal_coherence": None}])
        self.assertEqual(ranked[0]["score_components"],
            {"metadata_alignment": 100, "readability": 0, "composition_clarity": 50, "temporal_coherence": 0})

if __name__ == "__main__":
    unittest.main()
