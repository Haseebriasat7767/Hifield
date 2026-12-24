import unittest

from app.platform_services import account_media_reference_allowed


class CharacterMediaTenantIsolationTests(unittest.TestCase):
    def test_account_can_reference_its_own_character_media(self):
        self.assertTrue(account_media_reference_allowed(
            "/media/characters/alice/retargeted/asset.json", "alice"
        ))

    def test_account_cannot_reference_another_users_character_media(self):
        self.assertFalse(account_media_reference_allowed(
            "/media/characters/bob/retargeted/asset.json", "alice"
        ))

    def test_rejects_traversal_encoded_and_query_paths(self):
        for path in (
            "/media/characters/alice/../bob/asset.glb",
            "/media/characters/alice/%2e%2e/bob/asset.glb",
            "/media/characters/alice/asset.glb?download=1",
            "/media/characters/alice\\\\..\\\\bob\\\\asset.glb",
        ):
            with self.subTest(path=path):
                self.assertFalse(account_media_reference_allowed(path, "alice"))

    def test_rejects_unindexed_media_namespaces(self):
        self.assertFalse(account_media_reference_allowed(
            "/media/renders/another-users-render.mp4", "alice"
        ))


if __name__ == "__main__":
    unittest.main()
