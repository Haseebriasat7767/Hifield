import unittest

from app.dialogue_correction import build_candidate_asset, build_delivery_instructions


class DialogueCorrectionTests(unittest.TestCase):
    def test_delivery_instructions_preserve_exact_words(self):
        result = build_delivery_instructions("Low, restrained performance.", "sad", "whisper")
        self.assertIn("Emotional intention: sad", result)
        self.assertIn("Vocal delivery: whisper", result)
        self.assertIn("do not add, omit, or paraphrase", result)
        self.assertIn("Low, restrained performance.", result)

    def test_rejects_unknown_delivery_presets(self):
        with self.assertRaisesRegex(ValueError, "emotion"):
            build_delivery_instructions("", "terrified-ish", "natural")
        with self.assertRaisesRegex(ValueError, "delivery"):
            build_delivery_instructions("", "neutral", "robotic")

    def test_candidate_is_separate_and_requires_approval(self):
        asset = build_candidate_asset(
            {"id": "take-2", "url": "/media/audio/take-2.mp3", "provider": "provider", "model": "voice"},
            character="Maya", text="I found it.", voice="alloy", start=3.5, duration=1.4,
            replaces_asset_id="take-1", emotion="fearful", delivery="restrained",
            lip_sync={"status": "aligned", "keyframe_count": 20},
        )
        self.assertEqual(asset["status"], "pending_approval")
        self.assertEqual(asset["replaces_asset_id"], "take-1")
        self.assertEqual(asset["text"], "I found it.")
        self.assertEqual(asset["lip_sync"]["status"], "aligned")


if __name__ == "__main__":
    unittest.main()
