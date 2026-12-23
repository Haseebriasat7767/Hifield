import unittest

from app.interaction_engine import (
    InteractionEngineError, solve_interactions, solve_two_bone_reach,
)


def sample_choreography():
    return {
        "format": "hifield_multi_character_choreography_v1",
        "project_id": "demo",
        "fps": 12,
        "duration_seconds": 2,
        "actors": [
            {"character_name": "A", "initial_stage_position": {"x": -0.2, "z": 0},
             "keyframes": [{"frame": 0, "time_seconds": 0, "stage_position": {"x": -0.2, "z": 0}},
                           {"frame": 12, "time_seconds": 1, "stage_position": {"x": 0, "z": 0}}]},
            {"character_name": "B", "initial_stage_position": {"x": 0.2, "z": 0},
             "keyframes": [{"frame": 0, "time_seconds": 0, "stage_position": {"x": 0.2, "z": 0}},
                           {"frame": 12, "time_seconds": 1, "stage_position": {"x": 0.1, "z": 0}}]},
        ],
    }


class InteractionEngineTests(unittest.TestCase):
    def test_two_bone_solver_returns_bounded_reach(self):
        result = solve_two_bone_reach([0, 1, 0], [0.3, 1, 0])
        self.assertTrue(result["reachable"])
        self.assertEqual(len(result["elbow"]), 3)
        self.assertEqual(result["reach_residual_metres"], 0)

    def test_unreachable_target_reports_residual(self):
        result = solve_two_bone_reach([0, 1, 0], [3, 1, 0])
        self.assertFalse(result["reachable"])
        self.assertGreater(result["reach_residual_metres"], 0)

    def test_collision_correction_separates_actors(self):
        report = solve_interactions(sample_choreography(), minimum_actor_separation=0.9)
        for a, b in zip(report["actors"][0]["keyframes"], report["actors"][1]["keyframes"]):
            distance = ((a["stage_position"]["x"] - b["stage_position"]["x"]) ** 2 +
                        (a["stage_position"]["z"] - b["stage_position"]["z"]) ** 2) ** 0.5
            self.assertGreaterEqual(distance + 1e-3, 0.9)

    def test_hand_contact_creates_elbow_and_wrist_targets(self):
        report = solve_interactions(sample_choreography(), events=[
            {"type": "hand_contact", "actor": "A", "hand": "right",
             "start_seconds": 0, "end_seconds": 1,
             "target_position": [0.4, 1.0, 0.5]},
        ])
        arm = report["actors"][0]["keyframes"][0]["interaction_joints"]["right_arm"]
        self.assertIn("elbow", arm)
        self.assertIn("wrist", arm)

    def test_prop_contact_resolves_prop_position(self):
        report = solve_interactions(sample_choreography(),
            props=[{"id": "cup", "position": [0.5, 1.0, 0.2]}],
            events=[{"type": "hand_contact", "actor": "A", "prop_id": "cup",
                     "start_seconds": 0, "end_seconds": 1}])
        self.assertEqual(report["actors"][0]["keyframes"][0]["interaction_joints"]["right_arm"]["target"], [0.5, 1.0, 0.2])

    def test_foot_lock_keeps_foot_anchor_constant(self):
        choreo = sample_choreography()
        report = solve_interactions(choreo, events=[
            {"type": "foot_lock", "actor": "A", "foot": "left",
             "start_seconds": 0, "end_seconds": 1},
        ])
        feet = [frame["foot_contacts"]["left"]["position"] for frame in report["actors"][0]["keyframes"]]
        self.assertEqual(feet[0], feet[1])

    def test_unknown_actor_and_prop_are_rejected(self):
        with self.assertRaises(InteractionEngineError):
            solve_interactions(sample_choreography(), events=[
                {"type": "foot_lock", "actor": "Missing", "start_seconds": 0, "end_seconds": 1}
            ])
        with self.assertRaises(InteractionEngineError):
            solve_interactions(sample_choreography(), events=[
                {"type": "hand_contact", "actor": "A", "prop_id": "ghost",
                 "start_seconds": 0, "end_seconds": 1}
            ])

    def test_keyframe_limit_is_enforced(self):
        choreo = sample_choreography()
        choreo["actors"][0]["keyframes"] = [{"time_seconds": i, "stage_position": {"x": 0, "z": 0}} for i in range(3000)]
        with self.assertRaises(InteractionEngineError):
            solve_interactions(choreo)

    def test_format_and_event_bounds_are_validated(self):
        with self.assertRaises(InteractionEngineError):
            solve_interactions({"format": "wrong"})
        with self.assertRaises(InteractionEngineError):
            solve_interactions(sample_choreography(), events=[
                {"type": "foot_lock", "actor": "A", "start_seconds": 2, "end_seconds": 1}
            ])


    def test_unreachable_hand_contact_emits_balance_guidance(self):
        report = solve_interactions(sample_choreography(), events=[
            {"type": "hand_contact", "actor": "A", "hand": "right",
             "start_seconds": 0, "end_seconds": 1, "target_position": [5, 1.5, 0]},
        ])
        frame = report["actors"][0]["keyframes"][0]
        self.assertEqual(frame["balance"]["status"], "reach_limited")
        self.assertFalse(frame["balance"]["root_shift_applied"])
        self.assertGreater(report["diagnostics"]["balance_warnings"], 0)


if __name__ == "__main__":
    unittest.main()
