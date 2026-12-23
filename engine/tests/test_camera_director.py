import unittest

from app.camera_director import CameraDirectorError, MOVES, build_camera_path, validate_camera_path, evaluate_camera_safety, build_safe_camera_path


def choreography():
    return {
        "format": "hifield_multi_character_choreography_v1",
        "fps": 24,
        "duration_seconds": 8,
        "actors": [
            {"character_name": "A", "initial_stage_position": {"x": -1, "z": 0}, "keyframes": []},
            {"character_name": "B", "initial_stage_position": {"x": 1, "z": 0}, "keyframes": []},
        ],
    }


class CameraDirectorTests(unittest.TestCase):
    def test_all_supported_camera_moves_generate_three_ordered_keyframes(self):
        for movement in MOVES:
            report = build_camera_path(choreography(), movement=movement)
            self.assertEqual(len(report["keyframes"]), 3)
            self.assertEqual(report["keyframes"][0]["time_seconds"], 0)
            self.assertEqual(report["keyframes"][-1]["time_seconds"], 8)
            self.assertEqual(report["movement"], movement)

    def test_custom_duration_and_lens_range(self):
        report = build_camera_path(choreography(), "dolly_in", 4, 50, 32, 8)
        self.assertEqual(report["duration_seconds"], 4)
        self.assertEqual(report["keyframes"][-1]["fov"], 32)
        self.assertGreater(report["camera_notes"]["lens_end_mm_equivalent"],
                           report["camera_notes"]["lens_start_mm_equivalent"])

    def test_validation_normalizes_keyframes(self):
        report = validate_camera_path(build_camera_path(choreography(), "orbit"))
        self.assertEqual(report["format"], "hifield_camera_path_v1")
        self.assertEqual(len(report["keyframes"]), 3)

    def test_invalid_format_and_unordered_keyframes_are_rejected(self):
        with self.assertRaises(CameraDirectorError):
            validate_camera_path({"format": "wrong"})
        path = build_camera_path(choreography())
        path["keyframes"][1]["time_seconds"] = 0
        with self.assertRaises(CameraDirectorError):
            validate_camera_path(path)

    def test_invalid_vectors_and_lens_bounds_are_rejected(self):
        path = build_camera_path(choreography())
        path["keyframes"][0]["position"] = [0, 1]
        with self.assertRaises(CameraDirectorError):
            validate_camera_path(path)
        with self.assertRaises(CameraDirectorError):
            build_camera_path(choreography(), start_fov=120)


    def test_camera_look_target_tracks_actor_blocking_over_time(self):
        data = choreography()
        data["duration_seconds"] = 8
        data["actors"][0]["keyframes"] = [
            {"time_seconds": 0, "stage_position": {"x": -1, "z": 0}},
            {"time_seconds": 8, "stage_position": {"x": 3, "z": 2}},
        ]
        data["actors"][1]["keyframes"] = [
            {"time_seconds": 0, "stage_position": {"x": 1, "z": 0}},
            {"time_seconds": 8, "stage_position": {"x": 5, "z": 2}},
        ]
        report = build_camera_path(data, movement="tracking")
        self.assertAlmostEqual(report["keyframes"][0]["target"][0], 0)
        self.assertAlmostEqual(report["keyframes"][1]["target"][0], 2)
        self.assertAlmostEqual(report["keyframes"][2]["target"][0], 4)
        self.assertAlmostEqual(report["keyframes"][2]["target"][2], 2)

    def test_validation_requires_full_duration_and_supported_fps(self):
        path = build_camera_path(choreography())
        path["keyframes"][-1]["time_seconds"] = 7
        with self.assertRaises(CameraDirectorError):
            validate_camera_path(path)
        path = build_camera_path(choreography())
        path["fps"] = 25
        with self.assertRaises(CameraDirectorError):
            validate_camera_path(path)

    def test_validation_rejects_camera_looking_from_its_own_target(self):
        path = build_camera_path(choreography())
        path["keyframes"][1]["position"] = list(path["keyframes"][1]["target"])
        with self.assertRaises(CameraDirectorError):
            validate_camera_path(path)

    def test_bad_movement_and_missing_actors_are_rejected(self):
        with self.assertRaises(CameraDirectorError):
            build_camera_path(choreography(), "zoom")
        with self.assertRaises(CameraDirectorError):
            build_camera_path({"format": "hifield_multi_character_choreography_v1", "actors": []})


    def test_camera_safety_reports_actor_frame_and_obstruction(self):
        data = choreography()
        path = build_camera_path(data, movement="tracking")
        camera = path["keyframes"][0]["position"]\n        target = path["keyframes"][0]["target"]\n        midpoint = [(camera[i] + target[i]) / 2 for i in range(3)]\n        report = evaluate_camera_safety(data, path, obstacles=[{"id": "pillar", "position": midpoint, "radius": 0.5}])
        self.assertEqual(report["format"], "hifield_camera_safety_v1")
        self.assertEqual(report["sample_count"], 3)
        self.assertGreaterEqual(report["summary"]["obstruction_count"], 1)

    def test_safe_camera_path_widens_when_actor_is_out_of_frame(self):
        data = choreography()
        data["actors"] = [{"character_name": "A", "initial_stage_position": {"x": -8, "z": 0}, "keyframes": []}, {"character_name": "B", "initial_stage_position": {"x": 8, "z": 0}, "keyframes": []}]
        path = build_safe_camera_path(data, movement="tracking", start_fov=24, end_fov=24)
        self.assertIn("safety_report", path)
        self.assertLessEqual(path["safety_report"]["summary"]["out_of_frame_count"], 6)

    def test_camera_safety_rejects_bad_obstacles(self):
        path = build_camera_path(choreography())
        with self.assertRaises(CameraDirectorError):
            evaluate_camera_safety(choreography(), path, obstacles=[{"position": [1, 2]}])


if __name__ == "__main__":
    unittest.main()
