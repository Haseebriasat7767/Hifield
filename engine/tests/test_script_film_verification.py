import unittest
from app.script_film_verification import build_script_verification_report, _dialogue_check, _dialogue_similarity

class ScriptFilmVerificationTests(unittest.TestCase):
    def setUp(self):
        self.director={"shot_sequence":[
            {"shot_id":"s1","scene_id":"scene1","duration_seconds":5,"timeline_start_seconds":0,
             "action":"Maya opens the locked door and finds the letter","dialogue_sync":"Maya speaks"},
            {"shot_id":"s2","scene_id":"scene1","duration_seconds":5,"timeline_start_seconds":5,
             "action":"Maya reads the letter"}]}
        self.semantic={"status":"screened","shot_analyses":[
            {"shot_id":"s1","frame_urls":["frame1"]},{"shot_id":"s2","frame_urls":["frame2"]}]}
        self.scenes=[{"scene_id":"scene1","description":"Maya discovers a letter in the locked room.",
            "required_actions":["opens the locked door","finds the letter"],
            "required_characters":["Maya"],"character_intentions":{"Maya":"She is afraid but determined."},
            "shot_requirements":[{"shot_id":"s1","expected_dialogue":[{"character":"Maya","text":"I finally found it."}]}]}]
    def analyzer(self, shot, scene, frames):
        if shot["shot_id"]=="s1":
            return {"action_status":"partial","action_evidence":"Door opens; letter not visible.",
                "character_checks":[{"name":"Maya","status":"visible"}],
                "intention_alignment":"partly_aligned","intention_evidence":"Hesitant posture.",
                "story_deviation":"possible","targeted_replacement":"Insert a close-up of the letter in Maya's hand.",
                "confidence":78}
        return {"action_status":"supported","action_evidence":"Maya reads the letter.",
            "character_checks":[{"name":"Maya","status":"visible"}],"intention_alignment":"aligned",
            "story_deviation":"none","targeted_replacement":"","confidence":90}
    def test_flags_action_gap_intention_and_targeted_replacement(self):
        r=build_script_verification_report(self.director,self.semantic,"Original screenplay.",self.scenes,
            visual_analyzer=self.analyzer,include_audio_transcription=False)
        self.assertEqual(r["shots_reviewed"],2)
        self.assertIn("required_action_gap",[x["code"] for x in r["findings"]])
        self.assertIn("character_intention_deviation",[x["code"] for x in r["findings"]])
        self.assertEqual(r["targeted_replacement_shots"][0]["shot_id"],"s1")
    def test_missing_required_character_creates_replacement_brief(self):
        def missing_character(shot, scene, frames):
            return {"action_status":"supported","action_evidence":"Action is visible.",
                "character_checks":[{"name":"Maya","status":"not_evident","visual_evidence":"No sampled frame shows Maya."}],
                "intention_alignment":"uncertain","story_deviation":"uncertain",
                "targeted_replacement":"Add a reaction close-up of Maya at the doorway.","confidence":65}
        r=build_script_verification_report(self.director,self.semantic,"Script.",self.scenes,
            visual_analyzer=missing_character,include_audio_transcription=False)
        self.assertIn("character_not_evident",[x["code"] for x in r["findings"]])
        self.assertEqual(r["targeted_replacement_shots"][0]["shot_id"],"s1")

    def test_dialogue_mismatch_is_flagged(self):
        r=build_script_verification_report(self.director,self.semantic,"Script.",self.scenes,
            visual_analyzer=self.analyzer,transcriber=lambda _:{"text":"The weather is sunny today.","language":"en"})
        self.assertIn("dialogue_deviation",[x["code"] for x in r["findings"]])
    def test_saved_dialogue_audio_is_transcribed_against_script_text(self):
        scenes=[{"scene_id":"scene1","shot_requirements":[{"shot_id":"s1"}]}]
        assets=[{"kind":"dialogue","start":0,"duration":5,"character":"Maya",
            "text":"I finally found it.","url":"/media/audio/00000000000000000000000000000000.mp3"}]
        r=build_script_verification_report(self.director,self.semantic,"Script.",scenes,assets,
            visual_analyzer=self.analyzer,
            asset_transcriber=lambda url:{"text":"I never found that.","language":"en"})
        self.assertEqual(r["shot_verifications"][0]["dialogue_verification"]["status"],"mismatch")
        self.assertIn("dialogue_deviation",[x["code"] for x in r["findings"]])
    def test_missing_transcript_is_unverified_not_pass(self):
        result=_dialogue_check([{"character":"Maya","text":"Hello"}],None,"No audio stream")
        self.assertEqual(result["status"],"unverified")
    def test_similarity_is_bounded(self):
        self.assertGreaterEqual(_dialogue_similarity("Hello world","Hello world"),0.99)
        self.assertLess(_dialogue_similarity("Hello world","Goodbye"),0.82)
    def test_requires_screenplay_or_scene_requirements(self):
        with self.assertRaisesRegex(ValueError,"Supply the original screenplay"):
            build_script_verification_report(self.director,self.semantic,"",[],visual_analyzer=self.analyzer)
    def test_rejects_stale_visual_report(self):
        with self.assertRaisesRegex(ValueError,"stale"):
            build_script_verification_report(self.director,{"status":"stale"},"Script.",self.scenes,
                visual_analyzer=self.analyzer)
if __name__=="__main__": unittest.main()
