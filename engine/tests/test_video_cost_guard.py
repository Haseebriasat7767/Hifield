from types import SimpleNamespace
from unittest.mock import patch

import pytest

from app import video
from app.providers import EngineConfigurationError


def test_video_inference_is_blocked_by_default_even_if_key_exists(monkeypatch):
    monkeypatch.setattr(video, "settings", SimpleNamespace(
        video_enabled=False, video_api_key="configured-but-not-approved",
        video_model="owner/model"
    ))
    with patch.object(video, "_request") as request:
        with pytest.raises(EngineConfigurationError, match="disabled"):
            video.submit_video_job({"prompt": "A cinematic scene"}, "user-1")
    request.assert_not_called()


def test_video_inference_requires_provider_credentials_after_opt_in(monkeypatch):
    monkeypatch.setattr(video, "settings", SimpleNamespace(
        video_enabled=True, video_api_key="", video_model="owner/model"
    ))
    with patch.object(video, "_request") as request:
        with pytest.raises(EngineConfigurationError, match="not configured"):
            video.submit_video_job({"prompt": "A cinematic scene"}, "user-1")
    request.assert_not_called()
