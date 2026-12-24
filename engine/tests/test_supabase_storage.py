import pytest

from app.supabase_storage import object_key


def test_object_key_is_namespaced_by_owner_and_project():
    assert object_key("user-123", "project-456", "renders/final.mp4") == (
        "user-123/project-456/renders/final.mp4"
    )


@pytest.mark.parametrize(
    "owner,project,filename",
    [
        ("../other-user", "project", "file.png"),
        ("user", "../../other-project", "file.png"),
        ("user", "project", "../secret.txt"),
        ("user", "project", "/absolute/path.txt"),
        ("user", "project", "folder\\\\escape.txt"),
    ],
)
def test_object_key_rejects_path_traversal(owner, project, filename):
    with pytest.raises(ValueError):
        object_key(owner, project, filename)


def test_resumable_upload_sends_bounded_tus_chunks(monkeypatch, tmp_path):
    from types import SimpleNamespace
    from urllib.request import Request
    import urllib.request
    import app.supabase_storage as storage

    source = tmp_path / "large.mp4"
    source.write_bytes(b"x" * (6 * 1024 * 1024 + 17))
    monkeypatch.setattr(storage, "settings", SimpleNamespace(
        supabase_url="https://projectref.supabase.co",
        supabase_service_role_key="service-secret",
        supabase_storage_bucket="hifield-assets",
    ))
    monkeypatch.setattr(storage, "_resumable_endpoint",
                        lambda: "https://projectref.storage.supabase.co/storage/v1/upload/resumable")
    calls = []

    class Response:
        def __init__(self, status, headers):
            self.status = status
            self.headers = headers
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False

    def fake_urlopen(request, timeout):
        calls.append(request)
        if request.method == "POST":
            return Response(201, {"Location": "https://projectref.storage.supabase.co/storage/v1/upload/resumable/session"})
        offset = int(request.headers["Upload-offset"])
        return Response(204, {"Upload-Offset": str(offset + len(request.data))})

    monkeypatch.setattr(urllib.request, "urlopen", fake_urlopen)
    result = storage._upload_resumable("alice", "project-1", "renders/large.mp4", source, "video/mp4")
    assert result["size_bytes"] == source.stat().st_size
    assert [request.method for request in calls] == ["POST", "PATCH", "PATCH"]
    assert len(calls[1].data) == 6 * 1024 * 1024
    assert len(calls[2].data) == 17
    assert calls[0].headers["Upload-length"] == str(source.stat().st_size)
    assert calls[0].headers["Authorization"] == "Bearer service-secret"
