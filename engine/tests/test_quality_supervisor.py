import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from app.quality_supervisor import _frame_metrics, inspect_plan_quality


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
            return {"shot_id": shot_id, "video_url": url, "metadata": {}, "status": "passed",
                    "samples": [{"mean_luminance": value}] * 3, "findings": []}
        with patch("app.quality_supervisor.inspect_shot", side_effect=fake_inspect):
            report = inspect_plan_quality("plan", jobs)
        self.assertEqual(report["warnings"], 1)
        self.assertEqual(report["shots"][1]["findings"][0]["code"], "adjacent_exposure_jump")
        self.assertEqual(report["status"], "awaiting_human_approval")

    def test_plan_rejects_incomplete_shots(self):
        with self.assertRaises(ValueError):
            inspect_plan_quality("plan", [{"id": "a", "status": "running", "result": None}])


if __name__ == "__main__":
    unittest.main()
