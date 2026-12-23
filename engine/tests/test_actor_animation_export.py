import copy
import unittest
from app.actor_animation_export import build_actor_animation_package, ActorAnimationError

class ActorAnimationExportTests(unittest.TestCase):
    def setUp(self):
        self.report={"format":"hifield_reactive_choreography_v1","fps":24,"duration_seconds":2,
                     "reactive_id":"r1","directives":[{"actor":"Maya","type":"interruption","time_seconds":0.5,
                     "duration_seconds":0.8,"intensity":0.8,"gesture":"point","emotion":"angry","attention_target":"Omar"}]}
        self.tracks={"Maya":{"body_track":{"keyframes":[{"time_seconds":0,"body_channels":{"spine_pitch":0.1}},
                 {"time_seconds":1,"body_channels":{"spine_pitch":0.2}}]},
                 "facial_track":{"keyframes":[{"time_seconds":0.5,"channels":{"jaw_open":0.7}}]}}}
    def test_merges_body_face_and_reactive_events(self):
        result=build_actor_animation_package(self.report,self.tracks)
        actor=result["actors"][0]
        self.assertEqual(result["format"],"hifield_actor_animation_v1")
        self.assertIn("jaw_open",next(f for f in actor["keyframes"] if f["frame"]==12)["facial_channels"])
        self.assertTrue(any(f["body_channels"].get("upper_arm_swing.R",0)<0 for f in actor["keyframes"]))
        self.assertEqual(actor["summary"]["event_count"],1)
    def test_custom_aliases_override_defaults(self):
        result=build_actor_animation_package(self.report,self.tracks,{"Maya":{"bone_aliases":{"head_pitch":["mixamorig:Head"]}}})
        self.assertEqual(result["actors"][0]["bone_aliases"]["head_pitch"],["mixamorig:Head"])
    def test_source_tracks_not_mutated(self):
        original=copy.deepcopy(self.tracks)
        build_actor_animation_package(self.report,self.tracks)
        self.assertEqual(self.tracks,original)
    def test_clamps_channels_and_preserves_facial_channels(self):
        tracks={"Maya":{"body_track":{"keyframes":[{"time_seconds":0,"body_channels":{"spine_pitch":8}}]},
                       "facial_track":{"keyframes":[{"time_seconds":0,"channels":{"smile":2}}]}}}
        result=build_actor_animation_package(self.report,tracks)
        self.assertEqual(result["actors"][0]["keyframes"][0]["body_channels"]["spine_pitch"],1)
        self.assertEqual(result["actors"][0]["keyframes"][0]["facial_channels"]["smile"],1)
    def test_rejects_bad_format_and_nan(self):
        with self.assertRaises(ActorAnimationError): build_actor_animation_package({},self.tracks)
        bad={"Maya":{"body_track":{"keyframes":[{"time_seconds":float("nan"),"body_channels":{}}]}}}
        with self.assertRaises(ActorAnimationError): build_actor_animation_package(self.report,bad)
    def test_multiple_actors_and_missing_actor_track(self):
        tracks={**self.tracks,"Omar":{"body_track":{"keyframes":[]}}}
        result=build_actor_animation_package(self.report,tracks)
        self.assertEqual(result["actor_count"],2)
