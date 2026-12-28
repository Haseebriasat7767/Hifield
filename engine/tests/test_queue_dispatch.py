import unittest
from unittest.mock import patch
from fastapi import HTTPException

from app import platform_services as platform


class QueueDispatchTests(unittest.TestCase):
    def setUp(self):
        self.job_id = "0123456789abcdef0123456789abcdef"
        self.owner_id = "1123456789abcdef0123456789abcdef"
        self.project_id = "2123456789abcdef0123456789abcdef"
        self.message = platform.JobWakeup(
            schema_version=1,
            type="job.wakeup",
            job_id=self.job_id,
            owner_id=self.owner_id,
            project_id=self.project_id,
            created_at="2026-12-29T00:00:00.000Z",
        )
        self.job = {
            "id": self.job_id,
            "user_id": self.owner_id,
            "kind": "orchestrator_shot",
            "payload": {"project_id": self.project_id},
            "status": "queued",
        }

    def test_dispatch_requires_worker_secret(self):
        with patch.object(platform, "WORKER_SECRET", "server-secret"):
            with self.assertRaises(HTTPException) as raised:
                platform.dispatch_queue_wakeup(self.message, "Bearer wrong", self.job_id)
        self.assertEqual(raised.exception.status_code, 403)

    def test_dispatch_accepts_only_existing_owner_and_project_scoped_job(self):
        with patch.object(platform, "WORKER_SECRET", "server-secret"), \
             patch.object(platform, "_supabase_platform_data_enabled", return_value=True), \
             patch("app.supabase_platform_store.get_job", return_value=self.job) as get_job:
            result = platform.dispatch_queue_wakeup(
                self.message, "Bearer server-secret", self.job_id
            )
        get_job.assert_called_once_with(self.job_id, self.owner_id)
        self.assertEqual(result["accepted"], True)
        self.assertEqual(result["dispatch"], "validated_against_durable_queue")
        self.assertEqual(result["job_id"], self.job_id)

    def test_dispatch_rejects_cross_owner_or_missing_job(self):
        with patch.object(platform, "WORKER_SECRET", "server-secret"), \
             patch.object(platform, "_supabase_platform_data_enabled", return_value=True), \
             patch("app.supabase_platform_store.get_job", return_value=None):
            with self.assertRaises(HTTPException) as raised:
                platform.dispatch_queue_wakeup(
                    self.message, "Bearer server-secret", self.job_id
                )
        self.assertEqual(raised.exception.status_code, 404)

    def test_dispatch_rejects_project_mismatch(self):
        wrong_project_job = {**self.job, "payload": {"project_id": "3123456789abcdef0123456789abcdef"}}
        with patch.object(platform, "WORKER_SECRET", "server-secret"), \
             patch.object(platform, "_supabase_platform_data_enabled", return_value=True), \
             patch("app.supabase_platform_store.get_job", return_value=wrong_project_job):
            with self.assertRaises(HTTPException) as raised:
                platform.dispatch_queue_wakeup(
                    self.message, "Bearer server-secret", self.job_id
                )
        self.assertEqual(raised.exception.status_code, 404)

    def test_dispatch_rejects_idempotency_key_mismatch(self):
        with patch.object(platform, "WORKER_SECRET", "server-secret"):
            with self.assertRaises(HTTPException) as raised:
                platform.dispatch_queue_wakeup(
                    self.message, "Bearer server-secret", "different-job"
                )
        self.assertEqual(raised.exception.status_code, 400)


if __name__ == "__main__":
    unittest.main()
