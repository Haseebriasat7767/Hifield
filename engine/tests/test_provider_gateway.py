import os
from types import SimpleNamespace
from unittest.mock import patch

from app import provider_gateway


def _settings(**overrides):
    values = {
        "provider": "openai_compatible", "api_key": "", "model": "text-model",
        "image_model": "image-model", "audio_model": "speech-model",
        "video_model": "owner/video-model", "video_api_key": "", "video_enabled": False,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_task_specific_fallbacks_take_precedence_over_global(monkeypatch):
    monkeypatch.setenv("HIFIELD_MODEL_FALLBACKS", "global-fallback")
    monkeypatch.setenv("HIFIELD_TEXT_MODEL_FALLBACKS", "text-fallback-a,text-fallback-b")
    with patch.object(provider_gateway, "settings", _settings()):
        result = provider_gateway.candidates("text", "openai_compatible", "primary")
    assert [item["model"] for item in result] == [
        "primary", "text-fallback-a", "text-fallback-b"
    ]


def test_provider_readiness_requires_credentials_and_explicit_video_opt_in(monkeypatch):
    monkeypatch.setenv("HIFIELD_MODEL_ROUTES", "{}")
    with patch.object(provider_gateway, "settings", _settings()):
        result = provider_gateway.describe_routes()
    assert result["text"]["configured"] is False
    assert "provider_api_key" in result["text"]["missing_requirements"]
    assert result["video"]["configured"] is False
    assert set(result["video"]["missing_requirements"]) == {
        "provider_api_key", "explicit_video_opt_in"
    }


def test_video_route_reports_ready_only_when_key_and_opt_in_exist(monkeypatch):
    monkeypatch.setenv("HIFIELD_MODEL_ROUTES", "{}")
    with patch.object(provider_gateway, "settings", _settings(
        api_key="text-key", video_api_key="video-key", video_enabled=True
    )):
        result = provider_gateway.describe_routes()
    assert result["text"]["configured"] is True
    assert result["video"]["configured"] is True
    assert result["video"]["missing_requirements"] == []
