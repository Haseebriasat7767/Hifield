import unittest
from unittest.mock import patch

from app.platform_services import account_media_reference_allowed, account_media_url_owned, approved_character_reference_url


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

    def test_reused_character_media_must_belong_to_requesting_account(self):
        self.assertTrue(account_media_url_owned(
            "/media/characters/alice/images/frame.png", "alice"
        ))
        self.assertFalse(account_media_url_owned(
            "/media/characters/bob/images/frame.png", "alice"
        ))

    def test_account_audio_assets_are_tenant_owned(self):
        self.assertTrue(account_media_url_owned(
            "/media/characters/alice/audio/voice.mp3", "alice"
        ))
        self.assertFalse(account_media_url_owned(
            "/media/characters/bob/audio/voice.mp3", "alice"
        ))

    def test_video_media_requires_owned_video_job(self):
        with patch("app.video.video_job_owned_by", return_value=False):
            self.assertFalse(account_media_url_owned("/media/videos/job123.mp4", "alice"))
        with patch("app.video.video_job_owned_by", return_value=True):
            self.assertTrue(account_media_url_owned("/media/videos/job123.mp4", "alice"))

    def test_render_media_requires_owned_render_job(self):
        with patch("app.render_queue.get_job", side_effect=FileNotFoundError):
            self.assertFalse(account_media_url_owned("/media/renders/job123.mp4", "alice"))
        with patch("app.render_queue.get_job", return_value={"job_id": "job123"}):
            self.assertTrue(account_media_url_owned("/media/renders/job123.mp4", "alice"))

    def test_project_media_requires_owned_project(self):
        with patch("app.projects.project_owned_by", return_value=False):
            self.assertFalse(account_media_url_owned(
                "/media/camera_paths/project-b/path.json", "alice"
            ))
        with patch("app.projects.project_owned_by", return_value=True):
            self.assertTrue(account_media_url_owned(
                "/media/camera_paths/project-a/path.json", "alice"
            ))


    def test_private_supabase_render_input_requires_matching_owner_and_owned_project(self):
        reference = "supabase-object://alice/project-a/assets/clip.mp4"
        clean_asset = [{"media_url": reference, "metadata": {"scan_status": "available"}}]
        with patch("app.projects.project_owned_by", return_value=True), patch("app.projects.list_assets", return_value=clean_asset):
            self.assertTrue(account_media_url_owned(reference, "alice"))
        with patch("app.projects.project_owned_by", return_value=False), patch("app.projects.list_assets", return_value=clean_asset):
            self.assertFalse(account_media_url_owned(reference, "alice"))
        with patch("app.projects.project_owned_by", return_value=True), patch("app.projects.list_assets", return_value=[{"media_url": reference, "metadata": {"scan_status": "pending_scan"}}]):
            self.assertFalse(account_media_url_owned(reference, "alice"))
        self.assertFalse(account_media_url_owned(reference, "bob"))
        self.assertFalse(account_media_url_owned(
            "supabase-object://alice/project-a/../private.mp4", "alice"
        ))


    def test_private_character_library_object_is_account_scoped(self):
        reference = "supabase-object://alice/character-library/characters/rigged.glb"
        self.assertTrue(account_media_url_owned(reference, "alice"))
        self.assertFalse(account_media_url_owned(reference, "bob"))
        self.assertFalse(account_media_url_owned(
            "supabase-object://alice/character-library/../private.glb", "alice"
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
