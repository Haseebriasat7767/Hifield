import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.meshy_adapter import MeshyError, submit_image_to_3d, submit_multi_image_to_3d, submit_rigging, get_rigging_task, get_image_to_3d_task, download_generated_glb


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

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-7.5", meshy_texture_model="meshy-7"))
    @patch("app.meshy_adapter._request")
    def test_multi_image_submits_ordered_views_and_remesh(self, request):
        request.return_value = ({"id": "multi-123", "status": "PENDING"}, {"Retry-After": "6"})
        urls = ["https://cdn.example/front.png", "https://cdn.example/left.png", "https://cdn.example/back.png"]
        result = submit_multi_image_to_3d(urls, texture_prompt="preserve the blue coat")
        payload = request.call_args.args[2]
        self.assertEqual(request.call_args.args[:2], ("/multi-image-to-3d", "POST"))
        self.assertEqual(payload["image_urls"], urls)
        self.assertEqual(payload["ai_model"], "meshy-7.5")
        self.assertTrue(payload["should_remesh"])
        self.assertEqual(payload["target_polycount"], 30000)
        self.assertEqual(result["generation_mode"], "multi_image")
        self.assertEqual(result["reference_image_count"], 3)

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-7.5", meshy_texture_model="meshy-7"))
    def test_multi_image_rejects_smart_topology_model(self):
        with self.assertRaises(MeshyError):
            submit_multi_image_to_3d(["https://cdn.example/front.png", "https://cdn.example/back.png"], ai_model="meshy-t3-preview")

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-7.5", meshy_texture_model="meshy-7"))
    @patch("app.meshy_adapter._request")
    def test_rigging_submission_uses_selected_skeleton(self, request):
        request.return_value = ({"id": "rig-123", "status": "PENDING"}, {"Retry-After": "8"})
        result = submit_rigging("mesh-task-123", skeleton_template="blender_rigify_basic_human", height_meters=1.8)
        self.assertEqual(request.call_args.args[:2], ("/rigging", "POST"))
        self.assertEqual(request.call_args.args[2]["input_task_id"], "mesh-task-123")
        self.assertEqual(request.call_args.args[2]["animation_type"], "biped")
        self.assertEqual(result["skeleton_template"], "blender_rigify_basic_human")

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-7.5", meshy_texture_model="meshy-7"))
    @patch("app.meshy_adapter._request")
    def test_rigging_status_normalizes_rigged_and_animation_urls(self, request):
        request.return_value = ({"status": "SUCCEEDED", "progress": 100, "output": {"rigged_character_glb_url": "https://assets.meshy.ai/rig.glb", "basic_animations": {"walking_glb_url": "https://assets.meshy.ai/walk.glb", "running_glb_url": "https://assets.meshy.ai/run.glb"}}}, {})
        result = get_rigging_task("rig_123")
        self.assertEqual(result["status"], "succeeded")
        self.assertEqual(result["rigged_glb_url"], "https://assets.meshy.ai/rig.glb")
        self.assertEqual(result["walking_glb_url"], "https://assets.meshy.ai/walk.glb")
        self.assertEqual(result["running_glb_url"], "https://assets.meshy.ai/run.glb")

    @patch("app.meshy_adapter.settings", SimpleNamespace(meshy_api_key="test-key", meshy_model="meshy-7.5", meshy_texture_model="meshy-7"))
    def test_rigging_rejects_invalid_height(self):
        with self.assertRaises(MeshyError):
            submit_rigging("mesh-task-123", height_meters=9.0)
    def test_download_rejects_non_meshy_host(self):
        with self.assertRaises(MeshyError):
            download_generated_glb("https://evil.example/model.glb", "u", "g")


if __name__ == "__main__":
    unittest.main()
