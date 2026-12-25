from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import video_continuity


def test_private_supabase_signed_video_is_downloaded_from_configured_project(monkeypatch):
    monkeypatch.setattr(video_continuity, "settings", SimpleNamespace(
        supabase_url="https://projectref.supabase.co",
        supabase_storage_bucket="hifield-assets",
    ))

    class Response:
        def __enter__(self):
            return self
        def __exit__(self, *args):
            return False
        def read(self, size=-1):
            if not hasattr(self, "sent"):
                self.sent = True
                return b"fake-mp4"
            return b""

    with patch("app.video_continuity.urllib.request.urlopen", return_value=Response()) as fetch:
        path = video_continuity._video_path(
            "https://projectref.supabase.co/storage/v1/object/sign/hifield-assets/"
            "owner/project/videos/shot.mp4?token=temporary"
        )
    fetch.assert_called_once()
    assert path.is_file()
    assert path.read_bytes() == b"fake-mp4"
    path.unlink(missing_ok=True)


@pytest.mark.parametrize("url", [
    "http://projectref.supabase.co/storage/v1/object/sign/hifield-assets/a/b/c.mp4?token=x",
    "https://attacker.example/storage/v1/object/sign/hifield-assets/a/b/c.mp4?token=x",
    "https://projectref.supabase.co/storage/v1/object/sign/other-bucket/a/b/c.mp4?token=x",
    "https://user:pass@projectref.supabase.co/storage/v1/object/sign/hifield-assets/a/b/c.mp4?token=x",
])
def test_private_video_retrieval_rejects_untrusted_urls(monkeypatch, url):
    monkeypatch.setattr(video_continuity, "settings", SimpleNamespace(
        supabase_url="https://projectref.supabase.co",
        supabase_storage_bucket="hifield-assets",
    ))
    with pytest.raises(video_continuity.VideoContinuityError):
        video_continuity._video_path(url)
