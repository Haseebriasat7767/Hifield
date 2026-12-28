import unittest

from app.film_assembly import inspect_plan_jobs, build_plan_edl


class FilmAssemblyTests(unittest.TestCase):
    def setUp(self):
        sequence = [
            {"shot_id": "s2", "order": 1, "transition": "cross-dissolve"},
            {"shot_id": "s1", "order": 2, "transition": "cut"},
        ]
        self.rows = [
            {"id": "j1", "status": "succeeded", "payload": {"plan_id": "p1", "assembly_sequence": sequence, "shot": {"shot_id": "s1", "duration_seconds": 4}}, "result": {"shot_id": "s1", "video_url": "/media/a.mp4", "duration_seconds": 4}},
            {"id": "j2", "status": "succeeded", "payload": {"plan_id": "p1", "assembly_sequence": sequence, "shot": {"shot_id": "s2", "duration_seconds": 5}}, "result": {"shot_id": "s2", "video_url": "/media/b.mp4", "duration_seconds": 5}},
        ]

    def test_readiness_reports_completed_shots(self):
        report = inspect_plan_jobs("p1", self.rows)
        self.assertTrue(report["ready"])
        self.assertEqual(report["ordered_shot_ids"], ["s2", "s1"])

    def test_edl_uses_editorial_sequence_and_local_assets(self):
        edl = build_plan_edl("p1", self.rows)
        self.assertEqual([clip["id"] for clip in edl["clips"]], ["s2", "s1"])
        self.assertEqual(edl["clips"][0]["transition"], "cut")
        self.assertEqual(edl["clips"][1]["transition"], "cross-dissolve")
        self.assertEqual(edl["duration_seconds"], 9)

    def test_missing_shot_blocks_assembly(self):
        rows = [self.rows[0], dict(self.rows[1], status="running", result=None)]
        report = inspect_plan_jobs("p1", rows)
        self.assertFalse(report["ready"])
        with self.assertRaisesRegex(ValueError, "Missing"):
            build_plan_edl("p1", rows)

    def test_optional_audio_is_time_aligned_on_audio_track(self):
        edl = build_plan_edl("p1", self.rows, voice_assets=[{"url": "/media/dialogue.mp3", "start": 1, "duration": 3}], music_assets=[{"url": "/media/music.mp3", "start": 0, "duration": 9, "volume": 35}])
        audio = [clip for clip in edl["clips"] if clip["track"] == "A1"]
        self.assertEqual(len(audio), 2)
        self.assertEqual(audio[0]["start"], 1)
        self.assertEqual(audio[1]["volume"], 35)


    def test_sound_effects_keep_their_audio_role(self):
        edl = build_plan_edl("p1", self.rows, music_assets=[
            {"id":"fx1","url":"/media/door.mp3","start":2,"duration":3,"kind":"sfx","volume":80},
            {"id":"bed1","url":"/media/score.mp3","start":0,"duration":9,"kind":"music","volume":30},
        ])
        audio = [clip for clip in edl["clips"] if clip["track"] == "A1"]
        self.assertEqual([clip["audio_role"] for clip in audio], ["sfx","music"])
        self.assertTrue(edl["assembly_report"]["sfx_generated"])
        self.assertTrue(edl["assembly_report"]["music_generated"])

    def test_external_media_url_is_rejected(self):
        rows = [dict(self.rows[0], result={"shot_id": "s1", "video_url": "https://example.com/a.mp4"}), self.rows[1]]
        with self.assertRaisesRegex(ValueError, "private Supabase"):
            build_plan_edl("p1", rows)

    def test_private_supabase_video_and_audio_references_are_accepted(self):
        signed = "https://project.supabase.co/storage/v1/object/sign/hifield-assets/alice/videos/a.mp4?token=secret"
        rows = [dict(self.rows[0], result={"shot_id": "s1", "video_url": signed}), self.rows[1]]
        edl = build_plan_edl("p1", rows, voice_assets=[
            {"url": "supabase-object://alice/audio/generated/voice.mp3", "start": 0, "duration": 2}
        ])
        self.assertEqual(edl["clips"][1]["url"], signed)
        self.assertEqual(edl["clips"][2]["url"], "supabase-object://alice/audio/generated/voice.mp3")

    def test_untrusted_supabase_url_without_signed_path_is_rejected(self):
        rows = [dict(self.rows[0], result={"shot_id": "s1", "video_url": "https://project.supabase.co/anything.mp4"}), self.rows[1]]
        with self.assertRaisesRegex(ValueError, "private Supabase"):
            build_plan_edl("p1", rows)


if __name__ == "__main__":
    unittest.main()
