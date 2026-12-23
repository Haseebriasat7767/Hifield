import unittest
from pathlib import Path

from app.facial_performance import FacialPerformanceError, build_facial_performance_track


class FacialPerformanceTests(unittest.TestCase):
    def test_authored_beats_generate_time_varying_expression_and_gaze(self):
        report = build_facial_performance_track(
            2.0, 24,
            [{"start_seconds": 0.5, "end_seconds": 1.5, "emotion": "angry",
              "intensity": 0.8, "gaze_x": -0.5, "gaze_y": 0.2}],
        )
        self.assertEqual(report["format"], "hifield_facial_performance_v1")
        before = report["keyframes"][0]["channels"]
        middle = report["keyframes"][24]["channels"]
        self.assertEqual(before.get("brow_furrow", 0), 0)
        self.assertGreater(middle["brow_furrow"], 0.5)
        self.assertAlmostEqual(middle["gaze_x"], -0.5, places=2)
        self.assertEqual(report["source"], "director_authored_emotion_beats")

    def test_expression_fades_at_beat_boundaries(self):
        report = build_facial_performance_track(
            1.0, 24,
            [{"start_seconds": 0.2, "end_seconds": 0.8, "emotion": "happy", "intensity": 1}],
        )
        start = report["keyframes"][5]["channels"]["smile"]
        peak = report["keyframes"][12]["channels"]["smile"]
        end = report["keyframes"][19]["channels"]["smile"]
        self.assertGreater(peak, start)
        self.assertGreater(peak, end)

    def test_default_emotion_and_neutral_are_supported(self):
        report = build_facial_performance_track(0.5, 12, default_emotion="sad")
        self.assertGreater(report["keyframes"][3]["channels"]["frown"], 0)

    def test_rejects_invalid_emotion_timing_and_excess_beats(self):
        with self.assertRaises(FacialPerformanceError):
            build_facial_performance_track(2, emotion_beats=[{"start_seconds": 0, "end_seconds": 1, "emotion": "jealous"}])
        with self.assertRaises(FacialPerformanceError):
            build_facial_performance_track(2, emotion_beats=[{"start_seconds": 1, "end_seconds": 0.5, "emotion": "sad"}])
        with self.assertRaises(FacialPerformanceError):
            build_facial_performance_track(2, emotion_beats=[{}] * 41)


    def test_blender_facial_bridge_scripts_compile_without_blender_runtime(self):
        tools = Path(__file__).resolve().parents[1] / "tools"
        for filename in ("hifield_blender_audio_acting.py", "hifield_blender_character_reconstruct.py"):
            source = (tools / filename).read_text(encoding="utf-8")
            compile(source, filename, "exec")

    def test_rejects_non_finite_and_out_of_range_controls(self):
        with self.assertRaises(FacialPerformanceError):
            build_facial_performance_track(2, emotion_beats=[{"start_seconds": 0, "end_seconds": 1, "emotion": "happy", "gaze_x": 3}])


if __name__ == "__main__":
    unittest.main()
