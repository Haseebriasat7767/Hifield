import base64
import json
from types import SimpleNamespace
from unittest.mock import patch

from app import media


class _Response:
    def __init__(self, body):
        self.body = body
    def __enter__(self):
        return self
    def __exit__(self, *args):
        return False
    def read(self, *args):
        return self.body


def test_generated_image_is_uploaded_and_returns_private_signed_url(monkeypatch, tmp_path):
    image_bytes = b"\x89PNG\r\n\x1a\n" + b"pixels"
    monkeypatch.setattr(media, "settings", SimpleNamespace(
        api_key="test-key", provider="test", image_model="image-model",
        api_base="https://api.example/v1", request_timeout=10,
        media_dir=str(tmp_path), media_storage_backend="supabase",
    ))
    monkeypatch.setattr(media, "candidates", lambda *args: [{"provider": "test", "model": "image-model"}])
    monkeypatch.setattr(media, "api_base", lambda *args: "https://api.example/v1")
    monkeypatch.setattr(media.urllib.request, "urlopen", lambda *args, **kwargs: _Response(json.dumps({
        "data": [{"b64_json": base64.b64encode(image_bytes).decode()}]
    }).encode()))
    with patch("app.supabase_storage.upload_file", return_value={
        "bucket": "hifield-assets", "key": "alice/images/generated/shot.png"
    }) as upload, patch("app.supabase_storage.create_signed_download_url_for_key",
                         return_value="https://project.supabase.co/storage/v1/object/sign/hifield-assets/alice/images/generated/shot.png?token=x"), \
         patch("app.platform_services.record_usage_event"):
        result = media.generate_image("A cinematic shot", "1024x1024", "high", owner_id="alice")
    assert result["url"].startswith("https://project.supabase.co/")
    assert result["storage_ref"] == "supabase-object://alice/images/generated/shot.png"
    assert result["storage_object_key"] == "alice/images/generated/shot.png"
    upload.assert_called_once()
