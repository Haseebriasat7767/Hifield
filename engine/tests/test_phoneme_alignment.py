import unittest
from unittest.mock import patch

from app.phoneme_alignment import build_phoneme_timeline, phone_viseme, _fallback_phones


class PhonemeAlignmentTests(unittest.TestCase):
    def test_maps_articulatory_groups_to_visemes(self):
        self.assertEqual(phone_viseme("m"), "closed")
        self.assertEqual(phone_viseme("f"), "teeth")
        self.assertEqual(phone_viseme("u"), "round")
        self.assertEqual(phone_viseme("i"), "wide")
        self.assertEqual(phone_viseme("t"), "tongue")

    def test_estimated_phone_times_fill_word_interval(self):
        words = [{"word": "Maya", "start": 1.0, "end": 1.8}]
        with patch("app.phoneme_alignment.shutil.which", return_value=None):
            result = build_phoneme_timeline(words, fps=24)
        phones = result["phonemes"]
        self.assertGreaterEqual(len(phones), 2)
        self.assertAlmostEqual(phones[0]["start"], 1.0)
        self.assertAlmostEqual(phones[-1]["end"], 1.8)
        self.assertTrue(all(a["end"] <= b["start"] + 1e-6 for a,b in zip(phones,phones[1:])))
        self.assertEqual(result["method"], "grapheme_fallback_estimated")

    def test_handles_empty_and_rejects_invalid_fps(self):
        with patch("app.phoneme_alignment.shutil.which", return_value=None):
            self.assertEqual(build_phoneme_timeline([], fps=24)["phoneme_count"], 0)
            with self.assertRaises(ValueError):
                build_phoneme_timeline([], fps=60)

    def test_fallback_handles_common_digraphs(self):
        self.assertIn("tʃ", _fallback_phones("chair"))
        self.assertIn("ʃ", _fallback_phones("shout"))


if __name__ == "__main__":
    unittest.main()
