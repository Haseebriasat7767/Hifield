import copy
import unittest
from app.facial_acting_intelligence import direct_facial_acting


def track():
    return {"duration_seconds": 1.0, "fps": 24, "keyframes": [
        {"frame": i, "time_seconds": i / 24,
         "facial_channels": {"smile": 0.2, "jaw_open": 0.4, "gaze_x": 0.5}}
        for i in range(25)
    ]}


class FacialActingIntelligenceTests(unittest.TestCase):
    def test_asymmetry_and_gaze_are_authored_and_bounded(self):
        result = direct_facial_acting(track(), [{
            "emotion": "happy", "start_seconds": 0.1, "end_seconds": 0.8,
            "intensity": 0.9, "asymmetry": 0.8, "gaze_x": 0.1,
            "eye_contact": True,
        }])
        frame = result["keyframes"][10]["facial_channels"]
        self.assertIn("smile.L", frame)
        self.assertIn("smile.R", frame)
        self.assertLessEqual(frame["smile.L"], 1)
        self.assertLess(frame["gaze_x"], 0.5)

    def test_micro_expression_is_a_short_pulse(self):
        result = direct_facial_acting(track(), [{
            "emotion": "neutral", "start_seconds": 0, "end_seconds": 1,
            "micro_expression": "surprised", "micro_expression_seconds": 0.5,
        }])
        center = result["keyframes"][12]["facial_channels"]["eye_wide"]
        edge = result["keyframes"][0]["facial_channels"].get("eye_wide", 0)
        self.assertGreater(center, edge)
        self.assertGreater(result["summary"]["micro_expression_frames"], 0)

    def test_preserves_viseme_and_source(self):
        source = track()
        original = copy.deepcopy(source)
        result = direct_facial_acting(source, [{
            "emotion": "angry", "start_seconds": 0, "end_seconds": 1,
            "micro_expression": "sad", "micro_expression_seconds": 0.5,
        }])
        self.assertEqual(source, original)
        self.assertEqual(result["keyframes"][10]["facial_channels"]["jaw_open"], 0.4)

    def test_rejects_invalid_inputs(self):
        with self.assertRaises(ValueError):
            direct_facial_acting(track(), [{"emotion": "unknown", "start_seconds": 0, "end_seconds": 1}])
        with self.assertRaises(ValueError):
            direct_facial_acting(track(), [{"emotion": "happy", "start_seconds": 0, "end_seconds": 1, "asymmetry": 2}])


if __name__ == "__main__":
    unittest.main()
