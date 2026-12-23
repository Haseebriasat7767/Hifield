import unittest

from app.lip_sync_verification import score_lip_sync_observations


class VisualLipSyncTests(unittest.TestCase):
    def test_mouth_transitions_aligned_with_speech_score_higher(self):
        words = [{"word": "hello", "start": 0.5, "end": 1.5}]
        aligned = [
            {"time_seconds": 0.0, "face_visible": True, "mouth_aperture": 0.05, "confidence": .9},
            {"time_seconds": 0.5, "face_visible": True, "mouth_aperture": .45, "confidence": .9},
            {"time_seconds": 1.0, "face_visible": True, "mouth_aperture": .08, "confidence": .9},
            {"time_seconds": 1.5, "face_visible": True, "mouth_aperture": .55, "confidence": .9},
            {"time_seconds": 2.0, "face_visible": True, "mouth_aperture": .05, "confidence": .9},
        ]
        offbeat = [
            {"time_seconds": 0.0, "face_visible": True, "mouth_aperture": .05},
            {"time_seconds": 0.5, "face_visible": True, "mouth_aperture": .05},
            {"time_seconds": 1.0, "face_visible": True, "mouth_aperture": .05},
            {"time_seconds": 1.5, "face_visible": True, "mouth_aperture": .05},
            {"time_seconds": 2.0, "face_visible": True, "mouth_aperture": .65},
            {"time_seconds": 2.5, "face_visible": True, "mouth_aperture": .05},
        ]
        a = score_lip_sync_observations("s1", aligned, words)
        b = score_lip_sync_observations("s1", offbeat, words)
        self.assertGreater(a["score"], b["score"])
        self.assertEqual(a["status"], "review_required")

    def test_insufficient_face_or_words_returns_unknown(self):
        report = score_lip_sync_observations("s1", [
            {"time_seconds": 0, "face_visible": False, "mouth_aperture": None},
            {"time_seconds": .5, "face_visible": False, "mouth_aperture": None},
        ], [{"word": "hi", "start": 0, "end": 1}])
        self.assertEqual(report["status"], "insufficient_evidence")
        self.assertIsNone(report["score"])

    def test_invalid_duplicate_timestamps_rejected(self):
        frames = [{"time_seconds": 1, "face_visible": True, "mouth_aperture": .1},
                  {"time_seconds": 1, "face_visible": True, "mouth_aperture": .8}]
        with self.assertRaises(ValueError):
            score_lip_sync_observations("s1", frames, [{"word": "a", "start": 0, "end": 2}])

    def test_frame_and_word_limits(self):
        with self.assertRaises(ValueError):
            score_lip_sync_observations("s1", [{"time_seconds": i, "mouth_aperture": .1} for i in range(241)], [])
        with self.assertRaises(ValueError):
            score_lip_sync_observations("s1", [], [{"word": "x", "start": 0, "end": 1}]*2001)


if __name__ == "__main__":
    unittest.main()
