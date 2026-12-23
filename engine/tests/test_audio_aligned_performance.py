import unittest
from unittest.mock import patch

from app.audio_alignment import build_audio_aligned_animation


class AudioAlignedPerformanceTests(unittest.TestCase):
    @patch("app.audio_alignment.transcribe_word_timestamps")
    def test_builds_audio_timed_visemes_and_delivery_metadata(self, transcribe):
        transcribe.return_value = {
            "text": "Maya, I found it.",
            "words": [
                {"word": "Maya,", "start": 0.0, "end": 0.45},
                {"word": "I", "start": 0.55, "end": 0.68},
                {"word": "found", "start": 0.7, "end": 1.05},
                {"word": "it.", "start": 1.1, "end": 1.32},
            ],
            "duration_seconds": 1.32,
            "language": "en",
        }
        result = build_audio_aligned_animation(
            "plan-123", "Maya", "/media/audio/" + "a" * 32 + ".mp3",
            fps=24, emotion="fearful", delivery="restrained",
        )
        self.assertEqual(result["format"], "hifield_audio_aligned_facial_animation_v1")
        self.assertEqual(result["delivery"], "restrained")
        self.assertEqual(len(result["aligned_words"]), 4)
        self.assertEqual(result["timing_method"], "audio_word_timestamps_with_estimated_intra_word_visemes")
        self.assertGreater(result["keyframe_count"], 1)
        self.assertEqual(result["keyframes"][0]["time_seconds"], 0.0)
        self.assertIn("blink.L", result["keyframes"][0]["channels"])

    @patch("app.audio_alignment.transcribe_word_timestamps")
    def test_rejects_unknown_delivery(self, transcribe):
        transcribe.return_value = {
            "text": "Hello", "words": [{"word": "Hello", "start": 0, "end": 0.5}],
            "duration_seconds": 0.5, "language": "en",
        }
        with self.assertRaisesRegex(ValueError, "delivery"):
            build_audio_aligned_animation(
                "plan-123", "Maya", "/media/audio/" + "b" * 32 + ".mp3",
                delivery="robotic",
            )


if __name__ == "__main__":
    unittest.main()
