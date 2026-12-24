from pathlib import Path
from types import SimpleNamespace
import pytest

from app import media_storage


def test_remote_storage_is_opt_in(monkeypatch):
    monkeypatch.setattr(media_storage, "settings", SimpleNamespace(media_storage_backend="local"))
    assert media_storage.use_remote_media() is False
    monkeypatch.setattr(media_storage, "settings", SimpleNamespace(media_storage_backend="supabase"))
    assert media_storage.use_remote_media() is True


def test_unknown_storage_backend_fails_closed(monkeypatch):
    monkeypatch.setattr(media_storage, "settings", SimpleNamespace(media_storage_backend="public"))
    with pytest.raises(RuntimeError):
        media_storage.use_remote_media()


def test_upload_uses_owner_scoped_private_namespace(monkeypatch, tmp_path):
    source = tmp_path / "film.mp4"
    source.write_bytes(b"video")
    captured = {}
    def fake_upload(owner, project, filename, path, content_type):
        captured.update(owner=owner, project=project, filename=filename, path=path, content_type=content_type)
        return {"key": f"{owner}/{project}/{filename}"}
    monkeypatch.setattr("app.supabase_storage.upload_file", fake_upload)
    reference = media_storage.upload_render_output("user-1", "job-1", source)
    assert reference == "supabase-object://user-1/render-artifacts/renders/job-1.mp4"
    assert captured["owner"] == "user-1"
    assert captured["project"] == "render-artifacts"
    assert captured["content_type"] == "video/mp4"


def test_signed_url_requires_matching_owner(monkeypatch):
    reference = "supabase-object://alice/render-artifacts/renders/job.mp4"
    with pytest.raises(PermissionError):
        media_storage.resolve_private_media_reference(reference, "bob")
    captured = {}
    def fake_sign(key, expires_in):
        captured.update(key=key, expires_in=expires_in)
        return "https://signed.example/file"
    monkeypatch.setattr("app.supabase_storage.create_signed_download_url_for_key", fake_sign)
    assert media_storage.resolve_private_media_reference(reference, "alice") == "https://signed.example/file"
    assert captured == {"key": "alice/render-artifacts/renders/job.mp4", "expires_in": 300}


def test_signed_url_rejects_noncanonical_key():
    reference = "supabase-object://alice/render-artifacts/../other.mp4"
    with pytest.raises(PermissionError):
        media_storage.resolve_private_media_reference(reference, "alice")

def test_large_render_upload_uses_resumable_transport(monkeypatch, tmp_path):
    source = tmp_path / "large.mp4"
    source.write_bytes(b"x" * (6 * 1024 * 1024 + 1))
    captured = {}
    def fake_resumable(owner, project, filename, path, content_type):
        captured.update(owner=owner, project=project, filename=filename, path=path, content_type=content_type)
        return {"key": f"{owner}/{project}/{filename}", "resumable": True}
    monkeypatch.setattr("app.supabase_storage._upload_resumable", fake_resumable)
    from app.supabase_storage import upload_file
    result = upload_file("alice", "render-artifacts", "renders/large.mp4", source, "video/mp4")
    assert result["resumable"] is True
    assert captured["owner"] == "alice"
    assert captured["content_type"] == "video/mp4"


def test_private_render_input_rejects_other_owner():
    with pytest.raises(PermissionError):
        media_storage.download_render_input(
            "supabase-object://bob/project-1/assets/clip.mp4",
            "alice",
            Path("/tmp/should-not-download.mp4"),
        )
