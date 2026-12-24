import unittest
from unittest.mock import patch

from app.platform_services import account_media_reference_allowed, approved_character_reference_url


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

    def test_rejects_single_backslash_path_traversal(self):
        self.assertFalse(account_media_reference_allowed(
            "/media/characters/alice/..\\\\bob\\\\asset.glb", "alice"
        ))

    def test_remote_reference_requires_explicit_host_allowlist(self):
        with patch.dict("os.environ", {"HIFIELD_CHARACTER_REFERENCE_HOSTS": "images.example.com"}):
            self.assertTrue(approved_character_reference_url("https://images.example.com/a.png"))
            self.assertFalse(approved_character_reference_url("https://evil.example/a.png"))
            self.assertFalse(approved_character_reference_url("http://images.example.com/a.png"))
            self.assertFalse(approved_character_reference_url("https://images.example.com:8443/a.png"))
            self.assertFalse(approved_character_reference_url("https://user@images.example.com/a.png"))

    def test_rejects_unindexed_media_namespaces(self):
        self.assertFalse(account_media_reference_allowed(
            "/media/renders/another-users-render.mp4", "alice"
        ))


if __name__ == "__main__":
    unittest.main()
