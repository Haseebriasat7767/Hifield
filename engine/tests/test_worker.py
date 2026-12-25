import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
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
            conn.execute("CREATE TABLE plan_repair_tasks(id TEXT PRIMARY KEY,task_json TEXT NOT NULL,status TEXT NOT NULL)")
            now = 1000.0
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("generic", "u1", "generic_task", "{}", "queued", now, now),
            )
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("shot", "u1", "orchestrator_shot", json.dumps({"shot": {"shot_id": "S1"}}), "queued", now + 1, now + 1),
            )
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                ("repair", "u1", "orchestrator_repair", json.dumps({"repair_task_id": "repair-1"}), "queued", now + 2, now + 2),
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
        second = worker.claim_shot_job()
        self.assertEqual(second["id"], "repair")
        self.assertEqual(second["kind"], "orchestrator_repair")

    def test_repair_task_status_is_persisted(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO plan_repair_tasks(id,task_json,status) VALUES(?,?,?)",
                ("repair-1", json.dumps({"task_id": "repair-1"}), "queued"),
            )
        worker._update_repair_task("repair-1", "replacement_ready_for_review",
                                   {"replacement_video_url": "/media/repair.mp4"})
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute("SELECT task_json,status FROM plan_repair_tasks WHERE id='repair-1'").fetchone()
        self.assertEqual(row[1], "replacement_ready_for_review")
        self.assertEqual(json.loads(row[0])["replacement_video_url"], "/media/repair.mp4")

    def test_repair_execution_merges_and_checkpoints_provider_output(self):
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT INTO jobs(id,user_id,kind,payload,status,attempts,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?)",
                ("repair-running", "u1", "orchestrator_repair", "{}", "running", 1, 1000, 1000),
            )
        job = {
            "id": "repair-running", "user_id": "u1", "attempts": 1,
            "payload": {"plan_id": "plan-1", "repair_task_id": "repair-1",
                "repair_task": {"task_id": "repair-1", "shot_id": "S1",
                    "source_video_url": "/media/source.mp4", "source_duration_seconds": 12,
                    "target_timestamp_seconds": 5,
                    "canonical_references": [{"name": "Hero", "reference_image_url": "/media/hero.png"}],
                    "repair_prompt": "Correct the coat only.",
                    "neighbor_context": {"previous": {"video_url": "/media/prev.mp4"}, "next": {"video_url": "/media/next.mp4"}}}},
        }
        with patch.object(worker, "settings", SimpleNamespace(public_base_url="https://media.example", video_repair_model="kwaivgi/kling-v3-omni-video")), \
             patch.object(worker, "prepare_repair_references", return_value={
                 "reference_video_url": "https://media.example/segment.mp4",
                 "reference_image_urls": ["https://media.example/hero.png"],
                 "segment_start_seconds": 1.0, "segment_duration_seconds": 8.0,
                 "neighbor_frame_urls": ["/media/prev.jpg", "/media/next.jpg"]}), \
             patch.object(worker, "submit_kling_omni_repair", return_value={"job_id": "kling-local", "status": "starting"}) as submit, \
             patch.object(worker, "refresh_video_job", return_value={
                 "status": "succeeded", "video_url": "/media/videos/raw.mp4", "model": "kwaivgi/kling-v3-omni-video"}) as refresh, \
             patch.object(worker, "merge_replacement_segment", return_value="/media/repair_merged/final.mp4"), \
             patch.object(worker, "record_usage_event") as meter:
            result = worker.execute_repair_job(job)
            submit.assert_called_once()
            self.assertEqual(submit.call_args.kwargs["owner_id"], "u1")
            refresh.assert_called_once_with("kling-local", "u1")
            meter.assert_called_once()
            self.assertEqual(meter.call_args.args[4], 8.0)
        self.assertEqual(result["replacement_video_url"], "/media/repair_merged/final.mp4")
        self.assertEqual(result["generated_segment_url"], "/media/videos/raw.mp4")
        with sqlite3.connect(self.db_path) as conn:
            payload = json.loads(conn.execute("SELECT payload FROM jobs WHERE id='repair-running'").fetchone()[0])
        self.assertEqual(payload["provider_local_job_id"], "kling-local")

    def test_checkpoint_persists_provider_job_for_restart(self):
        claimed = worker.claim_shot_job()
        worker._checkpoint_provider_job(claimed["id"], "local-video-job")
        with sqlite3.connect(self.db_path) as conn:
            payload = json.loads(conn.execute("SELECT payload FROM jobs WHERE id='shot'").fetchone()[0])
        self.assertEqual(payload["provider_local_job_id"], "local-video-job")


    def test_repair_inputs_are_copied_to_private_shared_storage(self):
        from pathlib import Path
        media_root = Path(self.tmp.name) / "media"
        (media_root / "repair_inputs" / "repair-abc").mkdir(parents=True)
        (media_root / "repair_inputs" / "repair-abc" / "source_segment.mp4").write_bytes(b"video")
        (media_root / "repair_inputs" / "repair-abc" / "neighbor_1.jpg").write_bytes(b"frame")
        (media_root / "repair_inputs" / "repair-abc" / "neighbor_2.jpg").write_bytes(b"frame")
        (media_root / "identity.png").write_bytes(b"identity")
        prepared = {
            "source_segment_url": "/media/repair_inputs/repair-abc/source_segment.mp4",
            "reference_video_url": "https://studio.example/media/repair_inputs/repair-abc/source_segment.mp4",
            "reference_image_urls": [
                "https://studio.example/media/identity.png",
                "https://studio.example/media/repair_inputs/repair-abc/neighbor_1.jpg",
                "https://studio.example/media/repair_inputs/repair-abc/neighbor_2.jpg",
            ],
            "neighbor_frame_urls": [
                "/media/repair_inputs/repair-abc/neighbor_1.jpg",
                "/media/repair_inputs/repair-abc/neighbor_2.jpg",
            ],
        }
        with patch.object(worker, "settings", SimpleNamespace(
            media_storage_backend="supabase", public_base_url="https://studio.example"
        )):
            with patch("app.video_continuity.MEDIA_ROOT", media_root):
                with patch("app.supabase_storage.upload_file", return_value={
                    "bucket": "hifield-assets", "key": "owner/project/object"
                }) as upload:
                    with patch("app.supabase_storage.create_signed_download_url",
                               return_value="https://project.supabase.co/signed/object?token=x"):
                        shared = worker._share_repair_inputs(prepared, "owner", "project", "repair-task")
        self.assertEqual(upload.call_count, 4)
        self.assertTrue(shared["reference_video_url"].startswith("https://project.supabase.co/"))
        self.assertEqual(len(shared["reference_image_urls"]), 3)
        self.assertEqual(shared["neighbor_frame_urls"], [
            shared["reference_image_urls"][1], shared["reference_image_urls"][2]
        ])


    def test_repair_reuses_existing_private_identity_image(self):
        from pathlib import Path
        from types import SimpleNamespace
        media_root = Path(self.tmp.name) / "media"
        source = media_root / "repair_inputs" / "repair-private" / "source_segment.mp4"
        source.parent.mkdir(parents=True)
        source.write_bytes(b"video")
        prepared = {
            "source_segment_url": "/media/repair_inputs/repair-private/source_segment.mp4",
            "reference_image_urls": [
                "supabase-object://owner/project-1/assets/identity.png"
            ],
            "neighbor_frame_urls": [],
        }
        with patch.object(worker, "settings", SimpleNamespace(
            media_storage_backend="supabase", public_base_url="https://studio.example",
            supabase_url="https://projectref.supabase.co", supabase_storage_bucket="hifield-assets"
        )):
            with patch("app.video_continuity.MEDIA_ROOT", media_root):
                with patch("app.supabase_storage.upload_file", return_value={
                    "bucket": "hifield-assets", "key": "owner/project-1/repair_inputs/repair-private/ref_0_source_segment.mp4"
                }) as upload:
                    with patch("app.supabase_storage.create_signed_download_url",
                               return_value="https://projectref.supabase.co/source?token=x"):
                        with patch("app.supabase_storage.create_signed_download_url_for_key",
                                   return_value="https://projectref.supabase.co/identity?token=x") as sign:
                            shared = worker._share_repair_inputs(prepared, "owner", "project-1", "repair-private")
        self.assertEqual(upload.call_count, 1)
        sign.assert_called_once_with("owner/project-1/assets/identity.png", 300)
        self.assertEqual(shared["reference_image_urls"], ["https://projectref.supabase.co/identity?token=x"])


if __name__ == "__main__":
    unittest.main()
