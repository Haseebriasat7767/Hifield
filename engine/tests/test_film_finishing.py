import unittest

from app.render import build_video_grade_filter
from app.render_schemas import RenderClip


class FilmFinishingTests(unittest.TestCase):
    def test_render_schema_accepts_per_shot_grade(self):
        clip = RenderClip(
            id="shot-1", kind="video", url="/media/videos/shot.mp4",
            color_brightness=0.05, color_contrast=1.1,
            color_saturation=0.9, color_gamma=1.05, sharpen=0.4,
        )
        self.assertAlmostEqual(clip.color_brightness, 0.05)
        self.assertAlmostEqual(clip.sharpen, 0.4)

    def test_grade_filter_builds_eq_and_optional_sharpen(self):
        chain = build_video_grade_filter({
            "color_brightness": 0.05, "color_contrast": 1.1,
            "color_saturation": 0.9, "color_gamma": 1.05, "sharpen": 0.4,
        })
        self.assertIn("eq=brightness=0.050:contrast=1.100", chain)
        self.assertIn("unsharp=5:5:0.600", chain)

    def test_grade_filter_clamps_untrusted_values(self):
        chain = build_video_grade_filter({
            "color_brightness": 99, "color_contrast": 99,
            "color_saturation": -5, "color_gamma": 0, "sharpen": 8,
        })
        self.assertIn("brightness=0.200:contrast=2.000:saturation=0.000:gamma=0.500", chain)
        self.assertIn("unsharp=5:5:1.500", chain)

    def test_defaults_are_neutral(self):
        chain = build_video_grade_filter({})
        self.assertEqual(chain, "eq=brightness=0.000:contrast=1.000:saturation=1.000:gamma=1.000")


if __name__ == "__main__":
    unittest.main()
