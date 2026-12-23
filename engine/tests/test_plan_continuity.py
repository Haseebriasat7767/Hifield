import unittest

from pydantic import ValidationError

from app.platform_services import PlanIdentityReferenceBatch, ContinuityApproval, PlanMusicAssetBatch


class PlanContinuitySchemaTests(unittest.TestCase):
    def test_identity_reference_batch_requires_at_least_one_reference(self):
        with self.assertRaises(ValidationError):
            PlanIdentityReferenceBatch(references=[])

    def test_identity_reference_batch_limits_reference_count(self):
        refs = [
            {"name": f"Actor {i}", "reference_image_url": f"/media/actor-{i}.png"}
            for i in range(13)
        ]
        with self.assertRaises(ValidationError):
            PlanIdentityReferenceBatch(references=refs)

    def test_music_asset_batch_accepts_a_local_asset_shape(self):
        batch = PlanMusicAssetBatch(assets=[{"url": "/media/music.mp3", "volume": 35}])
        self.assertEqual(batch.assets[0].volume, 35)

    def test_approval_requires_a_review_note(self):
        with self.assertRaises(ValidationError):
            ContinuityApproval(note="short")

    def test_approval_can_explicitly_acknowledge_flags(self):
        approval = ContinuityApproval(
            acknowledge_flags=True,
            note="Reviewed flagged frames manually.",
        )
        self.assertTrue(approval.acknowledge_flags)


if __name__ == "__main__":
    unittest.main()
