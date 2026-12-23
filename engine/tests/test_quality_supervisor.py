import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from app.quality_supervisor import _frame_metrics, _temporal_metrics, _source_manifest, _estimate_global_translation, inspect_plan_quality


class QualitySupervisorTests(unittest.TestCase):
    def test_black_frame_is_measured(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "black.jpg"
            Image.new("RGB", (64, 64), (0, 0, 0)).save(path)
            metrics = _frame_metrics(path)
            self.assertEqual(metrics["black_pixel_ratio"], 1.0)
            self.assertEqual(metrics["mean_luminance"], 0.0)

    def test_plan_flags_large_adjacent_exposure_jump(self):
        jobs = [
            {"id": "a", "status": "succeeded", "payload": {"shot": {"shot_id": "shot-01"}}, "result": {"video_url": "/media/a.mp4"}},
            {"id": "b", "status": "succeeded", "payload": {"shot": {"shot_id": "shot-02"}}, "result": {"video_url": "/media/b.mp4"}},
        ]
        def fake_inspect(url, shot_id):
            value = 20 if shot_id == "shot-01" else 90
            return {"shot_id": shot_id, "video_url": url, "metadata": {"aspect_ratio": 16/9, "fps": "24/1"}, "status": "passed",
                    "samples": [{"mean_luminance": value, "mean_saturation": 0.25}] * 3, "samples_analyzed": 3, "quality_score": 100, "temporal_metrics": {}, "findings": []}
        with patch("app.quality_supervisor.inspect_shot", side_effect=fake_inspect), patch("app.quality_supervisor._source_manifest", return_value=[]):
            report = inspect_plan_quality("plan", jobs)
        self.assertEqual(report["warnings"], 1)
        self.assertEqual(report["shots"][1]["findings"][0]["code"], "adjacent_color_match")
        self.assertEqual(report["status"], "awaiting_human_approval")

    def test_plan_rejects_incomplete_shots(self):
        with self.assertRaises(ValueError):
            inspect_plan_quality("plan", [{"id": "a", "status": "running", "result": None}])

    def test_temporal_metrics_detect_alternating_exposure(self):
        samples = [{"mean_luminance": value, "frame_difference": 12}
                   for value in (20, 80, 20, 80, 20)]
        metrics = _temporal_metrics(samples)
        self.assertEqual(metrics["flicker_score"], 1.0)
        self.assertEqual(metrics["max_luminance_step"], 60)

    def test_frame_metrics_include_noise_and_composition_proxies(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "frame.jpg"
            image = Image.new("RGB", (64, 64), (80, 100, 120))
            image.save(path)
            metrics = _frame_metrics(path)
            self.assertIn("high_frequency_residual", metrics)
            self.assertIn("edge_centroid", metrics)
            self.assertEqual(len(metrics["edge_centroid"]), 2)

    def test_source_manifest_binds_review_to_job_version(self):
        jobs = [{"id": "job-1", "updated_at": 12.5, "payload": {"shot": {"shot_id": "shot-1"}},
                 "result": {"video_url": "/media/shot.mp4"}}]
        with tempfile.TemporaryDirectory() as folder:
            media = Path(folder) / "shot.mp4"
            media.write_bytes(b"video")
            with patch("app.quality_supervisor._resolve_video", return_value=media):
                manifest = _source_manifest(jobs)
            self.assertEqual(manifest[0]["video_url"], "/media/shot.mp4")
            self.assertEqual(manifest[0]["updated_at"], 12.5)
            self.assertEqual(manifest[0]["media_size_bytes"], 5)
            self.assertGreater(manifest[0]["media_modified_ns"], 0)

    def test_global_translation_is_zero_for_identical_textured_frames(self):
        with tempfile.TemporaryDirectory() as folder:
            first = Path(folder) / "first.png"
            second = Path(folder) / "second.png"
            image = Image.new("RGB", (64, 64))
            pixels = image.load()
            for y in range(64):
                for x in range(64):
                    pixels[x, y] = ((x * 17) % 256, (y * 23) % 256, ((x+y) * 11) % 256)
            image.save(first)
            image.save(second)
            motion = _estimate_global_translation(first, second)
            self.assertEqual(motion["x"], 0)
            self.assertEqual(motion["y"], 0)
            self.assertEqual(motion["magnitude"], 0.0)

    def test_temporal_metrics_aggregate_dense_optical_flow(self):
        samples = [
            {"mean_luminance": 40, "optical_flow": {"available": False}},
            {"mean_luminance": 42, "optical_flow": {"available": True, "global_dx": 2, "global_dy": 0, "global_magnitude": 2, "local_motion_residual": 1.5, "p95_magnitude": 4, "motion_coherence": 0.8}},
            {"mean_luminance": 43, "optical_flow": {"available": True, "global_dx": 6, "global_dy": 0, "global_magnitude": 6, "local_motion_residual": 2.5, "p95_magnitude": 7, "motion_coherence": 0.7}},
        ]
        metrics = _temporal_metrics(samples)
        self.assertEqual(metrics["optical_flow_pairs"], 2)
        self.assertEqual(metrics["optical_flow_global_motion_mean"], 4.0)
        self.assertEqual(metrics["optical_flow_local_motion_mean"], 2.0)
        self.assertEqual(metrics["optical_flow_jitter"], 4.0)

    def test_temporal_metrics_reports_flow_unavailable_without_pairs(self):
        metrics = _temporal_metrics([{"mean_luminance": 20}, {"mean_luminance": 22}])
        self.assertEqual(metrics["optical_flow_pairs"], 0)
        self.assertIsNone(metrics["optical_flow_global_motion_mean"])


if __name__ == "__main__":
    unittest.main()
