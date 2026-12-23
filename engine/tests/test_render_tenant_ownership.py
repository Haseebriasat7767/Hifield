import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import render_queue


class RenderTenantOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.patch = patch.object(render_queue, "DB_PATH", Path(self.temp.name) / "renders.sqlite3")
        self.patch.start()
        render_queue.initialize_queue()

    def tearDown(self):
        self.patch.stop()
        self.temp.cleanup()

    def test_render_job_is_visible_only_to_its_owner(self):
        job = {"job_id": "render-a", "title": "Private cut", "owner_id": "alice", "message": "Queued"}
        render_queue.create_job(job, {"edl": {"clips": []}})
        self.assertEqual(render_queue.get_job("render-a", "alice")["owner_id"], "alice")
        with self.assertRaises(FileNotFoundError):
            render_queue.get_job("render-a", "bob")

    def test_legacy_render_without_owner_is_not_visible_to_accounts(self):
        job = {"job_id": "legacy-render", "title": "Legacy", "message": "Queued"}
        render_queue.create_job(job, {"edl": {"clips": []}})
        with self.assertRaises(FileNotFoundError):
            render_queue.get_job("legacy-render", "alice")


if __name__ == "__main__":
    unittest.main()
