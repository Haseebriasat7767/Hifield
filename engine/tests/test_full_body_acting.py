import copy
import unittest
from app.full_body_acting import direct_full_body_acting


def sample():
    return {"duration_seconds": 1, "fps": 24, "keyframes": [
        {"frame": i, "time_seconds": i / 24,
         "body_channels": {"spine_pitch": 0.0, "upper_arm_swing.L": 0.0,
                          "upper_arm_swing.R": 0.0, "gaze_x": 0.0, "jaw_open": 0.2}}
        for i in range(25)
    ]}


class FullBodyActingTests(unittest.TestCase):
    def test_emotion_posture_and_gesture_coordinate(self):
        result = direct_full_body_acting(sample(), [{
            "emotion": "fearful", "start_seconds": 0.1, "end_seconds": 0.9,
            "intensity": 0.9, "gesture": "defensive", "posture": "withdrawn",
            "reaction": "threat", "gaze_x": -0.4,
        }])
        frame = result["keyframes"][10]["body_channels"]
        self.assertGreater(frame["clavicle_lift.L"], 0)
        self.assertGreater(frame["elbow_bend.R"], 0)
        self.assertGreater(frame["spine_pitch"], 0)
        self.assertEqual(frame["gaze_x"], -0.4)
        self.assertGreater(result["summary"]["reactive_frames"], 0)

    def test_reaction_and_gesture_are_authored(self):
        result = direct_full_body_acting(sample(), [{
            "emotion": "neutral", "start_seconds": 0, "end_seconds": 1,
            "reaction": "interruption", "gesture": "point",
        }])
        frame = result["keyframes"][12]["body_channels"]
        self.assertNotEqual(frame["head_yaw"], 0)
        self.assertNotEqual(frame["upper_arm_swing.R"], 0)

    def test_preserves_source_and_face_channels(self):
        source = sample()
        before = copy.deepcopy(source)
        result = direct_full_body_acting(source, [{
            "emotion": "happy", "start_seconds": 0, "end_seconds": 1,
            "gesture": "open",
        }])
        self.assertEqual(source, before)
        self.assertEqual(result["keyframes"][10]["body_channels"]["jaw_open"], 0.2)

    def test_rejects_invalid_beat(self):
        with self.assertRaises(ValueError):
            direct_full_body_acting(sample(), [{
                "emotion": "unknown", "start_seconds": 0, "end_seconds": 1,
            }])
        with self.assertRaises(ValueError):
            direct_full_body_acting(sample(), [{
                "emotion": "happy", "start_seconds": 0, "end_seconds": 1,
                "gesture": "teleport",
            }])


if __name__ == "__main__":
    unittest.main()
