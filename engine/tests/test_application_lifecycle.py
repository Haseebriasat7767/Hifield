import asyncio
import os
import unittest
from unittest.mock import patch

from app import main


class ApplicationLifecycleTests(unittest.TestCase):
    def test_startup_initializes_persistent_services_before_workers(self):
        calls = []
        with patch.dict(os.environ, {"HIFIELD_RENDER_WORKER_MODE": "embedded", "HIFIELD_REDIS_URL": ""}, clear=False), \
             patch.object(main, "init_platform", side_effect=lambda: calls.append("platform")), \
             patch.object(main, "init_commercial", side_effect=lambda: calls.append("commercial")), \
             patch.object(main, "initialize_projects", side_effect=lambda: calls.append("projects")), \
             patch.object(main, "initialize_continuity", side_effect=lambda: calls.append("continuity")), \
             patch.object(main, "initialize_visual_profiles", side_effect=lambda: calls.append("visual_profiles")), \
             patch.object(main, "start_render_worker", side_effect=lambda: calls.append("render_worker")):
            asyncio.run(main.start_background_workers())
        self.assertEqual(
            calls,
            ["platform", "commercial", "projects", "continuity", "visual_profiles", "render_worker"],
        )

    def test_external_render_worker_mode_does_not_start_embedded_thread(self):
        calls = []
        with patch.dict(os.environ, {"HIFIELD_RENDER_WORKER_MODE": "external", "HIFIELD_REDIS_URL": ""}, clear=False), \
             patch.object(main, "init_platform", side_effect=lambda: calls.append("platform")), \
             patch.object(main, "init_commercial", side_effect=lambda: calls.append("commercial")), \
             patch.object(main, "initialize_projects", side_effect=lambda: calls.append("projects")), \
             patch.object(main, "initialize_continuity", side_effect=lambda: calls.append("continuity")), \
             patch.object(main, "initialize_visual_profiles", side_effect=lambda: calls.append("visual_profiles")), \
             patch.object(main, "start_render_worker", side_effect=lambda: calls.append("render_worker")):
            asyncio.run(main.start_background_workers())
        self.assertNotIn("render_worker", calls)
        self.assertEqual(calls, ["platform", "commercial", "projects", "continuity", "visual_profiles"])

    def test_shutdown_stops_embedded_render_worker(self):
        with patch.object(main, "_RATE_REDIS", None), \
             patch.object(main, "stop_render_worker") as stop:
            asyncio.run(main.close_shared_rate_limiter())
        stop.assert_called_once()
