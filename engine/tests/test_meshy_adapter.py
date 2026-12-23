import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.meshy_adapter import MeshyError, submit_image_to_3d, get_image_to_3d_task, download_generated_glb


class MeshyAdapterTests(unittest.TestCase):
    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-t3-preview", meshy_texture_model="meshy-7"))
    @patch("app.meshy_adapter._request")
    def test_submit_uses_v2_character_and_pbr_settings(self, request):
        request.return_value = ({"id": "task-123", "status": "PENDING", "progress": 0, "consumed_credits": 30}, {"Retry-After": "7"})
        result = submit_image_to_3d("https://cdn.example/character.png", ai_model="meshy-t3-preview")
        payload = request.call_args.args[2]
        self.assertEqual(request.call_args.args[:2], ("/image-to-3d", "POST"))
        self.assertEqual(payload["ai_model"], "meshy-t3-preview")
        self.assertEqual(payload["topology"], "quad")
        self.assertEqual(payload["pose_mode"], "a-pose")
        self.assertTrue(payload["enable_pbr"])
        self.assertEqual(result["provider_task_id"], "task-123")
        self.assertEqual(result["retry_after"], 7)

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-t3-preview", meshy_texture_model="meshy-7"))
    def test_rejects_local_image_without_public_origin(self):
        with self.assertRaises(MeshyError):
            submit_image_to_3d("/media/character.png")

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-t3-preview", meshy_texture_model="meshy-7"))
    def test_rejects_unsupported_model(self):
        with self.assertRaises(MeshyError):
            submit_image_to_3d("https://cdn.example/a.png", ai_model="unknown")

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-t3-preview", meshy_texture_model="meshy-7"))
    @patch("app.meshy_adapter._request")
    def test_get_normalizes_task_output(self, request):
        request.return_value = ({
            "status": "SUCCEEDED", "progress": 100, "consumed_credits": 30,
            "output": {"model_urls": {"glb": "https://assets.meshy.ai/model.glb"}, "face_count": 7000},
        }, {})
        result = get_image_to_3d_task("task_123")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["model_url"], "https://assets.meshy.ai/model.glb")
        self.assertEqual(result["face_count"], 7000)

    def test_download_rejects_non_meshy_host(self):
        with self.assertRaises(MeshyError):
            download_generated_glb("https://evil.example/model.glb", "u", "g")


if __name__ == "__main__":
    unittest.main()
