import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from app import main


class ReadinessEndpointTests(unittest.TestCase):
    def test_local_mode_readiness_does_not_require_cloud_services(self):
        with patch.dict("os.environ", {
            "HIFIELD_AUTH_BACKEND": "sqlite",
            "HIFIELD_PLATFORM_DATA_BACKEND": "sqlite",
            "HIFIELD_PROJECTS_BACKEND": "sqlite",
            "HIFIELD_RENDER_QUEUE_BACKEND": "sqlite",
            "HIFIELD_MEDIA_STORAGE_BACKEND": "local",
            "HIFIELD_REDIS_URL": "",
            "RENDER": "",
        }, clear=False), patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            result = asyncio.run(main.readiness())
        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["checks"]["supabase"], "not_required")

    def test_cloud_mode_readiness_fails_when_supabase_is_unavailable(self):
        with patch.dict("os.environ", {
            "HIFIELD_AUTH_BACKEND": "supabase",
            "HIFIELD_PLATFORM_DATA_BACKEND": "supabase",
            "HIFIELD_PROJECTS_BACKEND": "supabase",
            "HIFIELD_RENDER_QUEUE_BACKEND": "supabase",
            "HIFIELD_MEDIA_STORAGE_BACKEND": "supabase",
            "HIFIELD_REDIS_URL": "",
            "RENDER": "",
        }, clear=False), patch("app.supabase_storage.storage_configured", return_value=False), \
             patch("shutil.which", return_value="/usr/bin/ffmpeg"):
            with self.assertRaises(main.HTTPException) as error:
                asyncio.run(main.readiness())
        self.assertEqual(error.exception.status_code, 503)
