import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app.audio_generation import AudioGenerationError, _save_audio, generate_music, generate_sound_effect


class AudioGenerationValidationTests(unittest.TestCase):
    def test_music_duration_is_bounded_before_provider_call(self):
        with patch.dict(os.environ, {"HIFIELD_STABILITY_API_KEY": "test-key"}):
            with self.assertRaisesRegex(AudioGenerationError, "between 1 and 180"):
                generate_music("A cinematic instrumental score", 181, "user-1")

    def test_sound_effect_duration_is_bounded_before_provider_call(self):
        with patch.dict(os.environ, {"HIFIELD_ELEVENLABS_API_KEY": "test-key"}):
            with self.assertRaisesRegex(AudioGenerationError, "between 0.5 and 30"):
                generate_sound_effect("A door slams in a hallway", 31, False, "user-1")

    def test_generated_audio_is_stored_in_account_namespace(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, {"HIFIELD_MEDIA_DIR": folder}
        ), patch("app.platform_services.record_usage_event"):
            result = _save_audio(
                b"ID3" + b"x" * 256, ".mp3", "test-provider", "test-model",
                "test score", "tenant-a", "music_generation",
            )
            self.assertEqual(
                result["url"].split("/")[:5],
                ["", "media", "characters", "tenant-a", "audio"],
            )
            self.assertTrue(
                (Path(folder) / "characters" / "tenant-a" / "audio" /
                 (result["id"] + ".mp3")).is_file()
            )

    def test_generated_audio_uses_private_shared_storage_when_enabled(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, {"HIFIELD_MEDIA_DIR": folder}
        ), patch("app.platform_services.record_usage_event"), \
             patch("app.audio_generation.settings", SimpleNamespace(media_storage_backend="supabase")), \
             patch("app.supabase_storage.upload_file", return_value={
                 "bucket": "hifield-assets", "key": "tenant-a/audio/generated/test.mp3"
             }) as upload:
            result = _save_audio(
                b"ID3" + b"x" * 256, ".mp3", "test-provider", "test-model",
                "test score", "tenant-a", "music_generation",
            )
        self.assertEqual(result["url"], "supabase-object://tenant-a/audio/generated/test.mp3")
        self.assertEqual(result["storage_bucket"], "hifield-assets")
        self.assertEqual(result["storage_object_key"], "tenant-a/audio/generated/test.mp3")
        upload.assert_called_once()

    def test_ownerless_audio_generation_is_rejected(self):
        with self.assertRaisesRegex(AudioGenerationError, "Authenticated account ownership"):
            generate_music("A score", 30, "")
        with self.assertRaisesRegex(AudioGenerationError, "Authenticated account ownership"):
            generate_sound_effect("A sound", 5, False, "")
        with self.assertRaisesRegex(AudioGenerationError, "Authenticated account ownership"):
            _save_audio(b"ID3" + b"x" * 256, ".mp3", "provider", "model", "prompt", "", "music")

    def test_music_requires_provider_key(self):
        with patch.dict(os.environ, {"HIFIELD_STABILITY_API_KEY": ""}):
            with self.assertRaisesRegex(AudioGenerationError, "HIFIELD_STABILITY_API_KEY"):
                generate_music("A cinematic instrumental score", 30, "user-1")

    def test_sfx_requires_provider_key(self):
        with patch.dict(os.environ, {"HIFIELD_ELEVENLABS_API_KEY": ""}):
            with self.assertRaisesRegex(AudioGenerationError, "HIFIELD_ELEVENLABS_API_KEY"):
                generate_sound_effect("A door slams in a hallway", 5, False, "user-1")


if __name__ == "__main__":
    unittest.main()
