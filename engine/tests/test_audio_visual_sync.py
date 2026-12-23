import unittest
from app.audio_visual_sync import build_audio_visual_sync_report

class AudioVisualSyncTests(unittest.TestCase):
    def setUp(self):
        self.jobs=[{"status":"succeeded","payload":{"plan_id":"p","shot":{"shot_id":"s1","scene_id":"a","duration_seconds":4},"assembly_sequence":[{"shot_id":"s1"},{"shot_id":"s2"}]},"result":{"video_url":"/media/s1.mp4","duration_seconds":4}},{"status":"succeeded","payload":{"plan_id":"p","shot":{"shot_id":"s2","scene_id":"b","duration_seconds":5}},"result":{"video_url":"/media/s2.mp4","duration_seconds":5}}]
        self.assets=[{"id":"d1","kind":"dialogue","character":"Maya","start":1,"duration":2,"url":"/media/d1.mp3"},{"id":"music1","kind":"music","start":0,"duration":9,"url":"/media/music.mp3"}]
        self.acting=[{"acting_id":"a1","dialogue_asset_id":"d1","duration_seconds":2.04,"keyframe_count":48,"phoneme_timeline":{"phoneme_count":12}}]
    def test_sequential_timeline_and_linked_acting(self):
        r=build_audio_visual_sync_report("p",self.jobs,self.assets,self.acting); self.assertEqual(r["shot_timeline"][1]["start_seconds"],4); self.assertEqual(r["summary"]["acting_tracks"],1); self.assertEqual(r["status"],"no_detected_timing_issues")
    def test_missing_acting_and_picture_coverage(self):
        r=build_audio_visual_sync_report("p",self.jobs,[{"id":"d2","kind":"dialogue","character":"Maya","start":8,"duration":3}],[]); codes={x["code"] for x in r["issues"]}; self.assertIn("missing_acting_track",codes); self.assertIn("dialogue_outside_picture",codes)
    def test_same_character_overlap(self):
        a=[{"id":"a","kind":"dialogue","character":"Maya","start":1,"duration":2},{"id":"b","kind":"dialogue","character":"maya","start":2,"duration":2}]; self.assertIn("same_character_dialogue_overlap",{x["code"] for x in build_audio_visual_sync_report("p",self.jobs,a,[])["issues"]})
    def test_acting_duration_drift(self):
        track=[{"dialogue_asset_id":"d1","duration_seconds":3}]; self.assertIn("acting_duration_drift",{x["code"] for x in build_audio_visual_sync_report("p",self.jobs,self.assets[:1],track)["issues"]})
    def test_detects_word_or_phoneme_timing_beyond_audio(self):
        track=[{"dialogue_asset_id":"d1","duration_seconds":2,"aligned_words":[{"word":"hello","start":0.2,"end":2.4}],"phoneme_timeline":{"phonemes":[{"phone":"h","start":0.1,"end":2.3}]}}]
        report=build_audio_visual_sync_report("p",self.jobs,self.assets[:1],track)
        self.assertIn("speech_timing_exceeds_audio",{x["code"] for x in report["issues"]})

    def test_ignores_pending_and_backup_takes(self):
        a=[{"id":"x","kind":"dialogue_candidate","start":0,"duration":2},{"id":"y","kind":"dialogue_backup","start":0,"duration":2}]; self.assertEqual(build_audio_visual_sync_report("p",self.jobs,a,[])["audio_timeline"],[])
    def test_rejects_bad_tolerance_and_missing_plan(self):
        with self.assertRaises(ValueError): build_audio_visual_sync_report("p",self.jobs,self.assets,[],2)
        with self.assertRaises(ValueError): build_audio_visual_sync_report("p",[],[],[])
