import copy
import unittest

from app.multi_choreography import build_choreography
from app.reactive_choreography import build_reactive_choreography, ReactiveChoreographyError


class ReactiveChoreographyTests(unittest.TestCase):
    def setUp(self):
        self.choreography = build_choreography(
            "reactive-test",
            [{"name": "Maya"}, {"name": "Omar"}, {"name": "Leena"}],
            [
                {"speaker": "Maya", "listener": "Omar", "start_seconds": 0, "duration_seconds": 2.0, "text": "We need to leave."},
                {"speaker": "Omar", "listener": "Maya", "start_seconds": 1.2, "duration_seconds": 1.5, "text": "Wait."},
                {"speaker": "Leena", "listener": "Maya", "start_seconds": 3.0, "duration_seconds": 1.0, "text": "I saw something."},
            ],
            {"shot_type": "two_shot"},
        )

    def test_speaker_listener_attention_and_turn_preparation(self):
        result = build_reactive_choreography(self.choreography)
        maya = result["actor_directives"]["Maya"]
        omar = result["actor_directives"]["Omar"]
        self.assertTrue(any(item["type"] == "speaking_attention" and item["attention_target"] == "Omar" for item in maya))
        self.assertTrue(any(item["type"] == "active_listening" and item["attention_target"] == "Maya" for item in omar))
        self.assertTrue(any(item["type"] == "turn_preparation" for item in omar))

    def test_overlapping_dialogue_creates_interruption_and_recovery(self):
        result = build_reactive_choreography(self.choreography)
        self.assertEqual(result["summary"]["interruption_count"], 1)
        self.assertTrue(any(item["type"] == "interrupted_reaction" for item in result["actor_directives"]["Maya"]))

    def test_authored_scene_events_create_partner_reaction(self):
        result = build_reactive_choreography(
            self.choreography,
            [{"type": "threat", "actor": "Leena", "target": "Maya", "time_seconds": 4.5,
              "duration_seconds": 1.2, "emotion": "fearful", "gesture": "defensive", "posture": "withdrawn"}],
        )
        self.assertTrue(any(item["type"] == "partner_reaction" for item in result["actor_directives"]["Maya"]))
        self.assertTrue(any(item["emotion"] == "fearful" for item in result["actor_directives"]["Leena"]))

    def test_camera_coverage_warning_for_off_camera_listener(self):
        result = build_reactive_choreography(
            self.choreography,
            camera_shots=[{"start_seconds": 0, "end_seconds": 2, "visible_characters": ["Maya"]}],
        )
        self.assertTrue(any(item["code"] == "active_actor_off_camera" and item["actor"] == "Omar"
                            for item in result["camera_coverage_warnings"]))

    def test_source_choreography_is_not_mutated(self):
        original = copy.deepcopy(self.choreography)
        build_reactive_choreography(self.choreography)
        self.assertEqual(self.choreography, original)

    def test_invalid_actor_and_event_are_rejected(self):
        with self.assertRaises(ReactiveChoreographyError):
            build_reactive_choreography({"format": "wrong"})
        with self.assertRaises(ReactiveChoreographyError):
            build_reactive_choreography(self.choreography, [{"type": "unknown", "actor": "Maya"}])

    def test_profile_gain_is_bounded(self):
        with self.assertRaises(ReactiveChoreographyError):
            build_reactive_choreography(self.choreography, actor_profiles={"Maya": {"reaction_gain": 3}})


if __name__ == "__main__":
    unittest.main()
