import unittest

from app.render_schemas import RenderClip
from app.film_assembly import build_plan_edl


class ProfessionalAudioMixTests(unittest.TestCase):
    def test_render_schema_preserves_audio_role_and_ducking(self):
        clip = RenderClip(
            id="score-1", kind="voice", url="/media/audio/score.mp3",
            track="A1", audio_role="music", dialogue_ducking=True,
        )
        self.assertEqual(clip.audio_role, "music")
        self.assertTrue(clip.dialogue_ducking)

    def test_plan_edl_preserves_effect_and_ambience_roles(self):
        rows = [{
            "status": "succeeded",
            "payload": {"plan_id": "plan-1", "shot": {"shot_id": "shot-1", "duration_seconds": 5}},
            "result": {"shot_id": "shot-1", "video_url": "/media/videos/shot.mp4", "duration_seconds": 5},
        }]
        edl = build_plan_edl("plan-1", rows, music_assets=[
            {"id": "fx", "url": "/media/audio/fx.mp3", "kind": "sfx", "duration": 2},
            {"id": "amb", "url": "/media/audio/amb.mp3", "kind": "ambience", "duration": 5},
        ])
        roles = {clip["id"]: clip["audio_role"] for clip in edl["clips"] if clip.get("kind") == "voice"}
        self.assertEqual(roles["fx"], "sfx")
        self.assertEqual(roles["amb"], "ambience")

    def test_plan_edl_carries_music_ducking_to_renderer(self):
        rows = [{
            "status": "succeeded",
            "payload": {"plan_id": "plan-1", "shot": {"shot_id": "shot-1", "duration_seconds": 5}},
            "result": {"shot_id": "shot-1", "video_url": "/media/videos/shot.mp4", "duration_seconds": 5},
        }]
        edl = build_plan_edl(
            "plan-1", rows,
            music_assets=[{
                "id": "score-1", "url": "/media/audio/score.mp3",
                "kind": "music", "duration": 5, "dialogue_ducking": True,
            }],
        )
        music = next(c for c in edl["clips"] if c.get("audio_role") == "music")
        self.assertTrue(music["dialogue_ducking"])


if __name__ == "__main__":
    unittest.main()
