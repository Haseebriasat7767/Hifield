import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from app import worker


class WorkerQueueTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "queue.sqlite3"
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "CREATE TABLE jobs(id TEXT PRIMARY KEY,user_id TEXT NOT NULL,kind TEXT NOT NULL,"
                "payload TEXT NOT NULL,status TEXT NOT NULL,attempts INTEGER NOT NULL DEFAULT 0,"
                "created_at REAL NOT NULL,updated_at REAL NOT NULL,lease_until REAL,result TEXT,error TEXT)"
            )
            now = 1000.0
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("generic", "u1", "generic_task", "{}", "queued", now, now),
            )
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("shot", "u1", "orchestrator_shot", json.dumps({"shot": {"shot_id": "S1"}}), "queued", now + 1, now + 1),
            )
        self.patch_db = patch.object(worker, "DB", self.db_path)
        self.patch_db.start()

    def tearDown(self):
        self.patch_db.stop()
        self.tmp.cleanup()

    def test_claim_only_takes_supported_shot_jobs(self):
        claimed = worker.claim_shot_job()
        self.assertEqual(claimed["id"], "shot")
        self.assertEqual(claimed["attempts"], 1)
        with sqlite3.connect(self.db_path) as conn:
            generic = conn.execute("SELECT status FROM jobs WHERE id='generic'").fetchone()[0]
            shot = conn.execute("SELECT status FROM jobs WHERE id='shot'").fetchone()[0]
        self.assertEqual(generic, "queued")
        self.assertEqual(shot, "running")

    def test_checkpoint_persists_provider_job_for_restart(self):
        claimed = worker.claim_shot_job()
        worker._checkpoint_provider_job(claimed["id"], "local-video-job")
        with sqlite3.connect(self.db_path) as conn:
            payload = json.loads(conn.execute("SELECT payload FROM jobs WHERE id='shot'").fetchone()[0])
        self.assertEqual(payload["provider_local_job_id"], "local-video-job")


if __name__ == "__main__":
    unittest.main()
