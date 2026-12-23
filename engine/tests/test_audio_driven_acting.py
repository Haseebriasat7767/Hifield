import unittest
from unittest.mock import patch

from app.acting_engine import build_audio_driven_acting


class AudioDrivenActingTests(unittest.TestCase):
    @patch("app.acting_engine.build_character_performance_director")
    @patch("app.acting_engine.build_audio_aligned_animation")
    @patch("app.acting_engine.build_phoneme_timeline")
    @patch("app.acting_engine.transcribe_word_timestamps")
    def test_combines_face_body_and_gaze_using_one_transcription(self, transcribe, phonemes, face_builder, body_builder):
        aligned = {
            "text": "Maya, look out.",
            "words": [{"word": "Maya,", "start": 0.0, "end": 0.4},
                      {"word": "look", "start": 0.5, "end": 0.8}],
            "duration_seconds": 1.0,
            "language": "en",
        }
        transcribe.return_value = aligned
        phonemes.return_value = {"format": "hifield_phoneme_timeline_v1", "method": "test", "phonemes": [{"word": "Maya,", "phone": "m", "viseme": "closed", "start": 0.0, "end": 0.2}], "phoneme_count": 1, "limitations": []}
        face_builder.return_value = {
            "duration_seconds": 1.0,
            "keyframes": [
                {"channels": {"jaw_open": 0.2, "blink.L": 0.0}, "word": "Maya,", "viseme": "open"},
                {"channels": {"jaw_open": 0.3}, "word": "look", "viseme": "open"},
            ],
        }
        body_builder.return_value = {
            "performance_id": "perf-1", "duration_seconds": 1.0,
            "vocal_features": {"peak_energy": 0.9}, "director_beats": [],
            "keyframes": [
                {"vocal_energy": 0.6, "pitch_hz": 160, "delivery_level": "steady",
                 "channels": {"head_pitch": 0.02, "gaze_x": 0.1, "upper_arm_swing.L": 0.2}},
                {"vocal_energy": 0.9, "pitch_hz": 190, "delivery_level": "strong",
                 "channels": {"head_pitch": 0.04, "gaze_y": -0.1}},
            ],
        }
        result = build_audio_driven_acting("plan-1", "Maya", "/media/audio/" + "a" * 32 + ".mp3",
                                           emotion="fearful", delivery="urgent")
        transcribe.assert_called_once()
        self.assertEqual(result["format"], "hifield_audio_driven_acting_v1")
        self.assertEqual(result["keyframe_count"], 2)
        self.assertEqual(result["keyframes"][0]["facial_channels"]["jaw_open"], 0.015)
        self.assertEqual(result["keyframes"][0]["phoneme"], "m")
        self.assertEqual(result["phoneme_timeline"]["method"], "test")
        self.assertEqual(result["facial_performance"]["source"], "director_authored_emotion_beats")
        self.assertIn("eye_wide", result["facial_performance"]["keyframes"][0]["channels"])
        self.assertEqual(result["keyframes"][0]["body_channels"]["gaze_x"], 0.1)
        self.assertIn("upper_arm_swing.L", result["channel_groups"]["body_and_gaze"])
        self.assertEqual(body_builder.call_args.kwargs["aligned_data"], aligned)
        self.assertEqual(face_builder.call_args.kwargs["aligned_data"], aligned)
        self.assertEqual(result["performance_style"], "emphatic")

    @patch("app.acting_engine.transcribe_word_timestamps")
    def test_rejects_invalid_delivery_and_fps_before_provider_call(self, transcribe):
        with self.assertRaisesRegex(ValueError, "delivery"):
            build_audio_driven_acting("plan-1", "Maya", "/media/audio/x", delivery="robotic")
        with self.assertRaisesRegex(ValueError, "FPS"):
            build_audio_driven_acting("plan-1", "Maya", "/media/audio/x", fps=60)
        transcribe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
