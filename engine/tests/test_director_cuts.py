import unittest
from copy import deepcopy

from app.director_cuts import build_director_cut_versions


class DirectorCutTests(unittest.TestCase):
    def test_creates_three_non_destructive_editable_edls(self):
        base = {
            "format": "HIFIELD_EDL_V1", "title": "Test Film", "width": 1920, "height": 1080, "fps": 24,
            "duration_seconds": 25,
            "clips": [
                {"id": "s1", "kind": "video", "track": "V1", "start": 0, "duration": 4, "trimIn": 0, "trimOut": 0, "transition": "cut", "url": "/media/1.mp4", "order": 0},
                {"id": "s2", "kind": "video", "track": "V1", "start": 4, "duration": 20, "trimIn": 0, "trimOut": 0, "transition": "cut", "url": "/media/2.mp4", "order": 1},
                {"id": "s3", "kind": "video", "track": "V1", "start": 24, "duration": 1, "trimIn": 0, "trimOut": 0, "transition": "cut", "url": "/media/3.mp4", "order": 2},
                {"id": "music", "kind": "voice", "track": "A1", "start": 0, "duration": 25, "trimIn": 0, "trimOut": 0, "url": "/media/music.mp3", "order": 3},
                {"id": "dialogue", "kind": "voice", "track": "A1", "start": 24, "duration": 1, "trimIn": 0, "trimOut": 0, "url": "/media/dialogue.mp3", "order": 4},
            ],
        }
        original = deepcopy(base)
        report = {
            "shot_sequence": [
                {"shot_id": "s1", "scene_id": "one"},
                {"shot_id": "s2", "scene_id": "two"},
                {"shot_id": "s3", "scene_id": "two"},
            ],
            "findings": [{"category": "pacing", "title": "Potentially overlong shot", "shot_ids": ["s2"]}],
        }
        versions = build_director_cut_versions(base, report)
        self.assertEqual([x["version_id"] for x in versions], ["original", "tight_pacing", "cinematic_transitions"])
        self.assertEqual(base, original)
        self.assertEqual(versions[0]["duration_seconds"], 25)
        self.assertEqual(versions[1]["duration_seconds"], 21)
        tight_clips = versions[1]["edl"]["clips"]
        self.assertEqual(next(x for x in tight_clips if x["id"] == "s2")["trimOut"], 4)
        self.assertEqual(next(x for x in tight_clips if x["id"] == "s3")["start"], 20)
        cinematic = versions[2]["edl"]["clips"]
        self.assertEqual(next(x for x in cinematic if x["id"] == "s2")["transition"], "cross-dissolve")
        self.assertEqual(next(x for x in cinematic if x["id"] == "s3")["transition"], "cut")
        self.assertEqual(next(x for x in tight_clips if x["id"] == "music")["start"], 0)
        self.assertEqual(next(x for x in tight_clips if x["id"] == "dialogue")["start"], 20)

    def test_no_long_shot_is_changed_without_director_finding(self):
        edl = {"title": "Film", "duration_seconds": 5, "clips": [
            {"id": "s1", "kind": "video", "track": "V1", "start": 0, "duration": 5, "trimIn": 0, "trimOut": 0, "transition": "cut", "order": 0}
        ]}
        versions = build_director_cut_versions(edl, {"shot_sequence": [{"shot_id": "s1", "scene_id": "a"}], "findings": []})
        self.assertEqual(versions[1]["duration_seconds"], 5)
        self.assertEqual(versions[1]["changes"], [])


if __name__ == "__main__":
    unittest.main()
