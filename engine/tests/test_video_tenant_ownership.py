import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import video


class VideoTenantOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.jobs_dir = Path(self.temp.name)
        self.jobs_patch = patch.object(video, "_jobs_dir", return_value=self.jobs_dir)
        self.jobs_patch.start()
        (self.jobs_dir / "video-alice.json").write_text(json.dumps({
            "job_id": "video-alice",
            "owner_id": "alice",
            "status": "succeeded",
            "video_url": "/media/videos/video-alice.mp4",
        }), encoding="utf-8")

    def tearDown(self):
        self.jobs_patch.stop()
        self.temp.cleanup()

    def test_video_job_owner_is_enforced(self):
        self.assertTrue(video.video_job_owned_by("video-alice", "alice"))
        self.assertFalse(video.video_job_owned_by("video-alice", "bob"))
        self.assertFalse(video.video_job_owned_by("missing", "alice"))

    def test_legacy_video_jobs_fail_closed(self):
        (self.jobs_dir / "legacy.json").write_text(json.dumps({
            "job_id": "legacy",
            "status": "succeeded",
        }), encoding="utf-8")
        self.assertFalse(video.video_job_owned_by("legacy", "alice"))
        with self.assertRaises(FileNotFoundError):
            video.refresh_video_job("legacy", user_id="alice")

    def test_status_lookup_rejects_other_account(self):
        with self.assertRaises(FileNotFoundError):
            video.refresh_video_job("video-alice", user_id="bob")


if __name__ == "__main__":
    unittest.main()
