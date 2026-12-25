from types import SimpleNamespace
from unittest.mock import patch

from app import audio_platform


def test_plan_music_uses_supabase_artifact_store_and_returns_signed_playback():
    generated = {
        "id": "asset-1",
        "url": "supabase-object://alice/audio/generated/asset-1.mp3",
        "storage_bucket": "hifield-assets",
        "storage_object_key": "alice/audio/generated/asset-1.mp3",
        "provider": "test",
        "model": "test-model",
        "duration_seconds": 12,
    }
    data = SimpleNamespace(
        prompt="A cinematic score", start=0, duration_seconds=12,
        volume=40, fade_in=1, fade_out=2,
    )
    with patch.object(audio_platform, "_supabase_platform_data_enabled", return_value=True), \
         patch.object(audio_platform, "_save_plan_record") as save, \
         patch("app.supabase_storage.create_signed_download_url_for_key",
               return_value="https://project.supabase.co/storage/v1/object/sign/hifield-assets/alice/audio/generated/asset-1.mp3?token=x"):
        asset = audio_platform._save("plan-1", "alice", "music", generated, data)
    save.assert_called_once()
    args = save.call_args.args
    assert args[0:4] == ("alice", "plan-1", "music_asset", "asset-1")
    assert args[4]["url"] == generated["url"]
    assert asset["url"].startswith("https://project.supabase.co/")
    assert asset["storage_ref"] == generated["url"]
