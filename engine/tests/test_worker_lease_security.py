import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import platform_services as platform


class WorkerLeaseSecurityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp.name) / "platform.sqlite3"
        self.db_patch = patch.object(platform, "DB", self.db_path)
        self.db_patch.start()
        self.secret_patch = patch.object(platform, "WORKER_SECRET", "worker-secret-for-tests")
        self.secret_patch.start()
        platform.init_platform()
        with platform.db() as conn:
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) "
                "VALUES(?,?,?,?,?,?,?)",
                ("job-1", "user-1", "render", "{}", "queued", 1.0, 1.0),
            )

    def tearDown(self):
        self.secret_patch.stop()
        self.db_patch.stop()
        self.temp.cleanup()

    def test_worker_secret_is_required(self):
        with self.assertRaises(HTTPException) as caught:
            platform.claim_job("wrong-secret")
        self.assertEqual(caught.exception.status_code, 403)

    def test_completion_requires_current_lease_token_and_is_single_use(self):
        claimed = platform.claim_job("worker-secret-for-tests")["job"]
        payload = platform.JobComplete(lease_token=claimed["lease_token"], result={"ok": True})
        result = platform.complete_job("job-1", payload, "worker-secret-for-tests")
        self.assertEqual(result["status"], "succeeded")
        with self.assertRaises(HTTPException) as caught:
            platform.complete_job("job-1", payload, "worker-secret-for-tests")
        self.assertEqual(caught.exception.status_code, 409)

    def test_wrong_lease_token_cannot_complete_job(self):
        claimed = platform.claim_job("worker-secret-for-tests")["job"]
        payload = platform.JobComplete(lease_token="x" * 40, result={"tampered": True})
        with self.assertRaises(HTTPException) as caught:
            platform.complete_job("job-1", payload, "worker-secret-for-tests")
        self.assertEqual(caught.exception.status_code, 409)

    def test_failure_releases_lease_and_requeues_with_bounded_attempts(self):
        claimed = platform.claim_job("worker-secret-for-tests")["job"]
        payload = platform.JobFailure(lease_token=claimed["lease_token"], error="temporary", retry=True)
        result = platform.fail_job("job-1", payload, "worker-secret-for-tests")
        self.assertEqual(result["status"], "queued")
        with platform.db() as conn:
            row = conn.execute("SELECT status,lease_token FROM jobs WHERE id='job-1'").fetchone()
        self.assertEqual(row["status"], "queued")
        self.assertIsNone(row["lease_token"])


if __name__ == "__main__":
    unittest.main()
