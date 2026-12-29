import base64

import pytest
from fastapi import HTTPException

from engine.app import hifield_cloud_api as cloud


def test_repository_url_only_accepts_github_https():
    assert cloud._validate_repository_url("https://github.com/acme/app.git") == "https://github.com/acme/app.git"
    with pytest.raises(HTTPException):
        cloud._validate_repository_url("http://github.com/acme/app")
    with pytest.raises(HTTPException):
        cloud._validate_repository_url("https://example.com/acme/app")


def test_owner_requires_authenticated_identity():
    assert cloud._owner({"id": "user-123"}) == "user-123"
    with pytest.raises(HTTPException) as error:
        cloud._owner({})
    assert error.value.status_code == 401


def test_encryption_key_fails_closed_when_missing(monkeypatch):
    monkeypatch.delenv("HIFIELD_CLOUD_ENCRYPTION_KEY", raising=False)
    with pytest.raises(HTTPException) as error:
        cloud._encryption_key()
    assert error.value.status_code == 503


def test_environment_values_are_authenticated_ciphertext(monkeypatch):
    cryptography = pytest.importorskip("cryptography")
    key = base64.urlsafe_b64encode(b"x" * 32).decode().rstrip("=")
    monkeypatch.setenv("HIFIELD_CLOUD_ENCRYPTION_KEY", key)
    stored = cloud._encrypt_env_value("do-not-store-plaintext", "owner", "service", "TOKEN")
    assert stored.startswith("\\x")
    assert "do-not-store-plaintext" not in stored
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    raw = bytes.fromhex(stored[2:])
    plaintext = AESGCM(b"x" * 32).decrypt(raw[:12], raw[12:], b"owner:service:TOKEN")
    assert plaintext == b"do-not-store-plaintext"
