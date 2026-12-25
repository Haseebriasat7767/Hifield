from types import SimpleNamespace
from unittest.mock import patch

from app import video


def test_provider_task_record_is_persisted_with_owner_and_private_object_reference(monkeypatch):
    settings = SimpleNamespace(
        auth_backend="supabase", platform_data_backend="supabase",
        supabase_url="https://project.supabase.co", supabase_service_role_key="service",
        video_api_base="https://api.replicate.com",
    )
    monkeypatch.setattr(video, "settings", settings)
    captured = {}
    with patch("app.supabase_platform_store.upsert_provider_task", side_effect=lambda row: captured.update(row) or row):
        video._persist_provider_task({
            "job_id": "job-1", "provider_job_id": "provider-1", "status": "succeeded",
            "model": "owner/model", "owner_id": "owner-1",
            "request": {"prompt": "test"}, "status_url": "https://api.replicate.com/v1/predictions/provider-1",
            "provider_base_url": "https://api.replicate.com",
            "storage_bucket": "hifield-assets", "storage_object_key": "owner-1/project-1/videos/job-1.mp4",
            "created_at": "2026-12-26T00:00:00+00:00",
        }, "owner-1")
    assert captured["id"] == "job-1"
    assert captured["user_id"] == "owner-1"
    assert captured["storage_object_key"] == "owner-1/project-1/videos/job-1.mp4"
    assert captured["provider_metadata"]["status_url"].startswith("https://api.replicate.com/")


def test_provider_task_can_be_rehydrated_after_worker_restart(monkeypatch):
    monkeypatch.setattr(video, "settings", SimpleNamespace(
        auth_backend="supabase", platform_data_backend="supabase",
        supabase_url="https://project.supabase.co", supabase_service_role_key="service",
    ))
    row = {
        "id": "job-2", "user_id": "owner-1", "provider_job_id": "provider-2",
        "status": "processing", "model": "owner/model", "request_payload": {"prompt": "resume"},
        "provider_metadata": {"status_url": "https://api.replicate.com/v1/predictions/provider-2",
                              "provider_base_url": "https://api.replicate.com"},
        "storage_bucket": None, "storage_object_key": None, "created_at": "2026-12-26T00:00:00+00:00",
    }
    with patch("app.supabase_platform_store.get_provider_task", return_value=row) as fetch:
        restored = video._load_provider_task("job-2", "owner-1")
    fetch.assert_called_once_with("job-2", "owner-1")
    assert restored["provider_job_id"] == "provider-2"
    assert restored["request"]["prompt"] == "resume"
    assert restored["status_url"].endswith("provider-2")


def test_provider_task_restore_is_owner_scoped(monkeypatch):
    monkeypatch.setattr(video, "settings", SimpleNamespace(
        auth_backend="supabase", platform_data_backend="supabase",
        supabase_url="https://project.supabase.co", supabase_service_role_key="service",
    ))
    with patch("app.supabase_platform_store.get_provider_task", return_value=None) as fetch:
        assert video._load_provider_task("job-3", "different-owner") is None
    fetch.assert_called_once_with("job-3", "different-owner")



def test_completed_provider_output_download_can_resume_after_worker_restart(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(video, "settings", SimpleNamespace(
        auth_backend="supabase", platform_data_backend="supabase",
        supabase_url="https://project.supabase.co", supabase_service_role_key="service",
        media_storage_backend="supabase", video_api_base="https://api.replicate.com",
    ))
    monkeypatch.setattr(video, "_jobs_dir", lambda: tmp_path)
    record = {
        "job_id": "job-pending", "owner_id": "owner-1", "status": "succeeded",
        "request": {"project_id": "project-1"},
        "pending_provider_output_url": "https://provider.example/generated.mp4",
        "created_at": "2026-12-26T00:00:00+00:00",
    }
    (tmp_path / "job-pending.json").write_text(json.dumps(record), encoding="utf-8")
    with patch.object(video, "_download_video", return_value="https://signed.example/fresh.mp4") as download:
        with patch.object(video, "_persist_provider_task") as persist:
            result = video.refresh_video_job("job-pending", "owner-1")
            download.assert_called_once_with(
        "https://provider.example/generated.mp4", "job-pending", "owner-1", "project-1", record
    )
    assert result["video_url"] == "https://signed.example/fresh.mp4"
    assert "pending_provider_output_url" not in json.loads((tmp_path / "job-pending.json").read_text())
    assert persist.call_count == 1
