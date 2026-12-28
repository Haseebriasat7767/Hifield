import unittest
from unittest.mock import patch

from fastapi import HTTPException
from app import platform_services


class LegacyUploadGateTests(unittest.TestCase):
    def test_legacy_upload_intent_is_disabled_by_default(self):
        with patch.dict("os.environ", {"HIFIELD_USER_UPLOADS_ENABLED": "false"}, clear=False):
            with self.assertRaises(HTTPException) as error:
                platform_services.storage_upload_intent({"filename": "frame.png", "content_type": "image/png", "size_bytes": 1024}, {"id": "alice"})
        self.assertEqual(error.exception.status_code, 503)

    def test_legacy_upload_intent_stays_disabled_with_supabase_metadata(self):
        with patch.dict("os.environ", {"HIFIELD_USER_UPLOADS_ENABLED": "true"}, clear=False), \
             patch.object(platform_services, "_supabase_platform_data_enabled", return_value=True):
            with self.assertRaises(HTTPException) as error:
                platform_services.storage_upload_intent({"filename": "frame.png", "content_type": "image/png", "size_bytes": 1024}, {"id": "alice"})
        self.assertEqual(error.exception.status_code, 503)
        self.assertIn("SQLite metadata", error.exception.detail)
