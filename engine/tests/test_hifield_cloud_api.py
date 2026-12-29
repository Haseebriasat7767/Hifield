import base64
import unittest
from unittest.mock import patch

from fastapi import HTTPException

from app import hifield_cloud_api as cloud


class HifieldCloudApiTests(unittest.TestCase):
    def test_repository_url_only_accepts_github_https(self):
        self.assertEqual(
            cloud._validate_repository_url("https://github.com/acme/app.git"),
            "https://github.com/acme/app.git",
        )
        with self.assertRaises(HTTPException):
            cloud._validate_repository_url("http://github.com/acme/app")
        with self.assertRaises(HTTPException):
            cloud._validate_repository_url("https://example.com/acme/app")

    def test_owner_requires_authenticated_identity(self):
        self.assertEqual(cloud._owner({"id": "user-123"}), "user-123")
        with self.assertRaises(HTTPException) as error:
            cloud._owner({})
        self.assertEqual(error.exception.status_code, 401)

    def test_encryption_key_fails_closed_when_missing(self):
        with patch.dict("os.environ", {}, clear=False):
            import os
            os.environ.pop("HIFIELD_CLOUD_ENCRYPTION_KEY", None)
            with self.assertRaises(HTTPException) as error:
                cloud._encryption_key()
        self.assertEqual(error.exception.status_code, 503)

    def test_environment_values_are_authenticated_ciphertext(self):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        except ImportError:
            self.skipTest("cryptography dependency is not installed")
        key = base64.urlsafe_b64encode(b"x" * 32).decode().rstrip("=")
        with patch.dict("os.environ", {"HIFIELD_CLOUD_ENCRYPTION_KEY": key}):
            stored = cloud._encrypt_env_value("do-not-store-plaintext", "owner", "service", "TOKEN")
        self.assertEqual(stored[:2], chr(92) + "x")
        self.assertNotIn("do-not-store-plaintext", stored)
        raw = bytes.fromhex(stored[2:])
        plaintext = AESGCM(b"x" * 32).decrypt(raw[:12], raw[12:], b"owner:service:TOKEN")
        self.assertEqual(plaintext, b"do-not-store-plaintext")

    def test_supabase_jwt_is_resolved_to_user_identity(self):
        class User:
            id = "supabase-user-1"
            email = "user@example.com"
        class Auth:
            def get_user(self, token):
                self.token = token
                return type("Response", (), {"user": User()})()
        class Client:
            auth = Auth()
        client = Client()
        with patch.object(cloud, "_client", return_value=client):
            user = cloud.cloud_current_user("Bearer signed-supabase-token")
        self.assertEqual(user["id"], "supabase-user-1")
        self.assertEqual(user["email"], "user@example.com")
        self.assertEqual(client.auth.token, "signed-supabase-token")

    def test_supabase_jwt_rejects_missing_authorization(self):
        with self.assertRaises(HTTPException) as error:
            cloud.cloud_current_user(None)
        self.assertEqual(error.exception.status_code, 401)


if __name__ == "__main__":
    unittest.main()
