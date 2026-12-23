import os
import unittest
from unittest.mock import patch

from app.audio_generation import AudioGenerationError, generate_music, generate_sound_effect


class AudioGenerationValidationTests(unittest.TestCase):
    def test_music_duration_is_bounded_before_provider_call(self):
        with patch.dict(os.environ, {"HIFIELD_STABILITY_API_KEY": "test-key"}):
            with self.assertRaisesRegex(AudioGenerationError, "between 1 and 180"):
                generate_music("A cinematic instrumental score", 181, "user-1")

    def test_sound_effect_duration_is_bounded_before_provider_call(self):
        with patch.dict(os.environ, {"HIFIELD_ELEVENLABS_API_KEY": "test-key"}):
            with self.assertRaisesRegex(AudioGenerationError, "between 0.5 and 30"):
                generate_sound_effect("A door slams in a hallway", 31, False, "user-1")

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
