import unittest
from app.story_intelligence import build_story_intelligence_report

class StoryIntelligenceTests(unittest.TestCase):
    def setUp(self):
        self.director={"shot_sequence":[
            {"shot_id":"a","scene_id":"one","duration_seconds":4,"action":"Establishing shot of a village"},
            {"shot_id":"b","scene_id":"one","duration_seconds":5,"action":"A stranger discovers a threat"},
            {"shot_id":"c","scene_id":"two","duration_seconds":6,"action":"The hero chases the thief"},
            {"shot_id":"d","scene_id":"three","duration_seconds":4,"action":"The hero escapes and returns home"}]}
        self.semantic={"status":"screened","shot_analyses":[
            {"shot_id":"a","status":"screened","visible_action":"A village is shown","visual_tone":"calm"},
            {"shot_id":"b","status":"screened","visible_action":"A stranger discovers danger","visual_tone":"tense"},
            {"shot_id":"c","status":"screened","visible_action":"A chase begins","movement_progression":"The subject runs"},
            {"shot_id":"d","status":"screened","visible_action":"The hero returns home","visual_tone":"calm"}]}
    def test_story_flow_maps_scenes_and_beats_in_order(self):
        r=build_story_intelligence_report(self.director,self.semantic)
        self.assertEqual(r["beat_sequence"],["orientation","goal_or_disruption","escalation","payoff_or_confrontation"])
        self.assertEqual([x["scene_id"] for x in r["scene_flow"]],["one","two","three"])
        self.assertEqual(r["shots_reviewed"],4)
        self.assertEqual(r["film_runtime_seconds"],19)
    def test_dialogue_overlap_is_counted(self):
        r=build_story_intelligence_report(self.director,self.semantic,[{"kind":"dialogue","start":4,"duration":3}])
        self.assertEqual(r["shot_evidence"][1]["dialogue_overlap_count"],1)
    def test_missing_visual_evidence_is_flagged(self):
        semantic={"status":"screened","shot_analyses":[self.semantic["shot_analyses"][0]]}
        r=build_story_intelligence_report(self.director,semantic)
        finding=next(x for x in r["findings"] if x["code"]=="visual_evidence_incomplete")
        self.assertEqual(finding["shot_ids"],["b","c","d"])
    def test_stale_semantic_review_is_rejected(self):
        with self.assertRaisesRegex(ValueError,"stale"):
            build_story_intelligence_report(self.director,{"status":"stale"})
    def test_empty_director_sequence_rejected(self):
        with self.assertRaisesRegex(ValueError,"shot sequence"):
            build_story_intelligence_report({},self.semantic)
if __name__=="__main__": unittest.main()
