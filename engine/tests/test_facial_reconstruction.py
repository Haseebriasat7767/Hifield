import unittest
from app.facial_reconstruction import reconstruct_facial_performance

def sample_track():
    return {
        "format": "hifield_audio_driven_acting_v1",
        "acting_id": "acting-1", "character_name": "Maya",
        "duration_seconds": 1.0, "fps": 24,
        "phoneme_timeline": {"phonemes": [
            {"phone":"m","viseme":"closed","start":0.0,"end":0.2,"word":"Maya"},
            {"phone":"a","viseme":"open","start":0.2,"end":0.55,"word":"Maya"},
            {"phone":"u","viseme":"round","start":0.55,"end":0.9,"word":"you"},
        ]},
        "facial_performance": {"beats":[{"emotion":"happy"}],"keyframes":[
            {"channels":{"smile":0.8,"cheek_raise":0.6,"gaze_x":0.2},"emotion":"happy"}
            for _ in range(24)
        ]},
        "keyframes":[
            {"frame":i,"time_seconds":i/24,"word":"Maya","facial_channels":{"blink.L":0.0},"body_channels":{"gaze_x":0.2}}
            for i in range(24)
        ],
    }

class FacialReconstructionTests(unittest.TestCase):
    def test_reconstructs_phone_articulation_and_authored_expression(self):
        result = reconstruct_facial_performance(sample_track())
        self.assertEqual(result["format"], "hifield_facial_reconstruction_v1")
        self.assertEqual(result["keyframe_count"], 24)
        self.assertIn("jaw_open", result["channel_groups"]["facial"])
        self.assertIn("smile", result["channel_groups"]["facial"])
        self.assertEqual(result["emotion_beats_used"], 1)
        self.assertIn("mouth_pucker", result["rig_target_aliases"])

    def test_coarticulation_crossfades_adjacent_visemes(self):
        result = reconstruct_facial_performance(sample_track(), transition_seconds=0.06, smoothing=0)
        around = [frame for frame in result["keyframes"] if 0.16 <= frame["time_seconds"] <= 0.24]
        self.assertTrue(any(frame["facial_channels"].get("mouth_closed",0) > 0 for frame in around))
        self.assertTrue(any(frame["facial_channels"].get("jaw_open",0) > 0 for frame in around))

    def test_rebuilds_missing_phone_timeline_from_aligned_words(self):
        source = sample_track()
        source["phoneme_timeline"] = {"phonemes": []}
        source["aligned_words"] = [{"word":"hello","start":0.0,"end":0.8}]
        result = reconstruct_facial_performance(source)
        self.assertGreater(result["phonemes_used"], 0)
        self.assertIn(result["phoneme_method"], {"espeak_ipa_phone_sequence_with_estimated_word_internal_timing", "grapheme_fallback_estimated"})
    def test_character_profile_can_disable_unsupported_controls(self):
        result = reconstruct_facial_performance(sample_track(), character_profile={
            "profile_id":"maya-rig-v1","expression_gain":0.5,"disabled_channels":["cheek_raise"]
        })
        self.assertNotIn("cheek_raise", result["channel_groups"]["facial"])
        self.assertEqual(result["character_profile"]["profile_id"], "maya-rig-v1")

    def test_preserves_source_and_rejects_invalid_controls(self):
        source = sample_track()
        before = source["keyframes"][0]["facial_channels"].copy()
        reconstruct_facial_performance(source)
        self.assertEqual(source["keyframes"][0]["facial_channels"], before)
        with self.assertRaises(ValueError):
            reconstruct_facial_performance(source, transition_seconds=0.5)
        with self.assertRaises(ValueError):
            reconstruct_facial_performance({**source,"format":"bad"})

if __name__ == "__main__":
    unittest.main()
