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


def test_signed_private_audio_url_is_owner_scoped(monkeypatch):
    from types import SimpleNamespace
    from app import platform_services
    from app.config import settings
    monkeypatch.setattr("app.config.settings", SimpleNamespace(
        supabase_url="https://projectref.supabase.co",
        supabase_storage_bucket="hifield-assets",
        project_backend="sqlite",
    ))
    own = ("https://projectref.supabase.co/storage/v1/object/sign/hifield-assets/"
           "alice/audio/generated/music.mp3?token=temporary")
    other = ("https://projectref.supabase.co/storage/v1/object/sign/hifield-assets/"
             "bob/audio/generated/music.mp3?token=temporary")
    assert platform_services.account_media_url_owned(own, "alice") is True
    assert platform_services.account_media_url_owned(own, "bob") is False
    assert platform_services.account_media_url_owned(other, "alice") is False


def test_render_resolves_signed_private_audio_to_worker_staging(monkeypatch, tmp_path):
    from app import render
    from types import SimpleNamespace
    captured = {}
    def fake_download(url, owner, destination, max_bytes):
        captured.update(url=url, owner=owner, destination=destination, max_bytes=max_bytes)
        Path(destination).parent.mkdir(parents=True, exist_ok=True)
        Path(destination).write_bytes(b"audio")
        return Path(destination)
    monkeypatch.setattr("app.supabase_storage.download_signed_object_url_to_file", fake_download)
    result = render._resolve_source(
        "https://projectref.supabase.co/storage/v1/object/sign/hifield-assets/alice/audio/a.mp3?token=x",
        "alice", tmp_path, "audio-0",
    )
    assert result.read_bytes() == b"audio"
    assert captured["owner"] == "alice"
    assert captured["max_bytes"] == render._MAX_FILE_BYTES


def test_separate_worker_stages_durable_object_reference(monkeypatch, tmp_path):
    from app import render
    from app import media_storage

    # Worker A persists a durable owner-scoped reference; Worker B receives only
    # that reference and stages bytes locally without relying on Worker A's disk.
    worker_a_reference = "supabase-object://alice/render-artifacts/renders/job-42.mp4"
    captured = {}
    def worker_b_download(reference, owner_id, destination):
        captured.update(reference=reference, owner_id=owner_id)
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(b"shared-render-bytes")
        return destination
    monkeypatch.setattr(media_storage, "download_render_input", worker_b_download)
    staged = render._resolve_source(worker_a_reference, "alice", tmp_path, "clip-0")
    assert staged.read_bytes() == b"shared-render-bytes"
    assert captured == {"reference": worker_a_reference, "owner_id": "alice"}


def test_separate_worker_rejects_foreign_durable_reference(monkeypatch, tmp_path):
    from app import render
    from app import media_storage

    reference = "supabase-object://bob/render-artifacts/renders/private.mp4"
    def deny(reference, owner_id, destination):
        raise PermissionError("owner mismatch")
    monkeypatch.setattr(media_storage, "download_render_input", deny)
    with pytest.raises(render.RenderError):
        render._resolve_source(reference, "alice", tmp_path, "clip-0")
