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
