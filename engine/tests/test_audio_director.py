import unittest
from unittest.mock import patch
from app.audio_director import build_audio_direction


class FakeProvider:
    def generate_json(self, system, prompt):
        return {
            "overall_mix_notes": ["Keep dialogue intelligible; leave headroom."],
            "cues": [
                {"cue_id":"M1","kind":"music","scene_id":"s1","shot_id":"sh1",
                 "start_offset_seconds":1.5,"duration_seconds":12,"prompt":"Sparse piano and warm strings, restrained cinematic instrumental score",
                 "volume_percent":32,"fade_in_seconds":2,"fade_out_seconds":3,"dialogue_ducking":True},
                {"cue_id":"BAD","kind":"sfx","scene_id":"wrong","shot_id":"missing",
                 "prompt":"A loud impact sound effect"},
                {"cue_id":"S1","kind":"sfx","scene_id":"s1","shot_id":"sh1",
                 "duration_seconds":99,"prompt":"A wooden door creaks open slowly in a quiet room",
                 "volume_percent":140}
            ]
        }


class AudioDirectorTests(unittest.TestCase):
    def test_cues_are_validated_and_bounded_to_shots(self):
        jobs=[{"payload":{"scene_id":"s1","shot":{"shot_id":"sh1","duration_seconds":5,
            "action_and_performance":"Actor opens a door","dialogue_sync":"No dialogue"}}}]
        with patch("app.audio_director.get_provider",return_value=FakeProvider()):
            result=build_audio_direction(jobs)
        self.assertEqual(result["cue_count"],2)
        music=result["cues"][0]
        self.assertEqual(music["kind"],"music")
        self.assertEqual(music["start_offset_seconds"],1.5)
        self.assertEqual(music["duration_seconds"],3.5)
        self.assertTrue(music["dialogue_ducking"])
        sfx=result["cues"][1]
        self.assertEqual(sfx["volume_percent"],100)
        self.assertEqual(sfx["duration_seconds"],5)

    def test_empty_shot_plan_rejected(self):
        with self.assertRaisesRegex(ValueError,"No planned shots"):
            build_audio_direction([])

    def test_empty_usable_cue_sheet_rejected(self):
        class EmptyProvider:
            def generate_json(self,*args):
                return {"cues":[{"kind":"music","scene_id":"s1","shot_id":"missing","prompt":"Long enough prompt"}]}
        jobs=[{"payload":{"scene_id":"s1","shot":{"shot_id":"sh1","duration_seconds":5}}}]
        with patch("app.audio_director.get_provider",return_value=EmptyProvider()):
            with self.assertRaisesRegex(ValueError,"no usable soundtrack cues"):
                build_audio_direction(jobs)


if __name__ == "__main__":
    unittest.main()
