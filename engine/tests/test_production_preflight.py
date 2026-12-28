import unittest

from app.production_preflight import evaluate_environment


class ProductionPreflightTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "HIFIELD_AUTH_SECRET": "a" * 48,
            "HIFIELD_WORKER_SECRET": "w" * 48,
            "HIFIELD_AUTH_BACKEND": "supabase",
            "HIFIELD_PLATFORM_DATA_BACKEND": "supabase",
            "HIFIELD_SQLITE_MIGRATION_VERIFIED": "true",
            "HIFIELD_ORCHESTRATOR_WORKER_DEPLOYED": "true",
            "HIFIELD_RENDER_WORKER_DEPLOYED": "true",
            "HIFIELD_API_KEY": "provider-secret",
            "HIFIELD_MODEL": "text-model",
            "HIFIELD_VIDEO_API_KEY": "video-secret",
            "HIFIELD_VIDEO_MODEL": "provider/video-model",
            "HIFIELD_PROJECTS_BACKEND": "supabase",
            "HIFIELD_RENDER_QUEUE_BACKEND": "supabase",
            "HIFIELD_MEDIA_STORAGE_BACKEND": "supabase",
            "SUPABASE_URL": "https://project-ref.supabase.co",
            "SUPABASE_SERVICE_ROLE_KEY": "server-only-secret",
            "HIFIELD_SUPABASE_STORAGE_BUCKET": "hifield-assets",
            "HIFIELD_MALWARE_SCAN_URL": "https://scanner.internal.example/v1/scan",
            "HIFIELD_MALWARE_SCAN_TOKEN": "scanner-token",
            "HIFIELD_REDIS_URL": "rediss://cache.internal.example:6380/0",
            "HIFIELD_PUBLIC_BASE_URL": "https://studio.example.com",
            "HIFIELD_CORS_ORIGINS": "https://studio.example.com,https://admin.example.com",
        }

    def test_complete_configuration_has_no_shape_blockers_but_never_claims_launch(self):
        report = evaluate_environment(self.env)
        self.assertEqual(report["blocker_count"], 0)
        self.assertEqual(report["status"], "configuration_present")
        self.assertFalse(report["launch_allowed"])
        self.assertTrue(report["limitations"])

    def test_supabase_auth_requires_project_url_and_backend_secret(self):
        valid = dict(self.env, HIFIELD_AUTH_BACKEND="supabase",
                     SUPABASE_URL="https://project-ref.supabase.co",
                     SUPABASE_SERVICE_ROLE_KEY="server-only-secret")
        report = evaluate_environment(valid)
        self.assertNotIn("supabase_auth_credentials", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])
        invalid = dict(valid, SUPABASE_SERVICE_ROLE_KEY="")
        report = evaluate_environment(invalid)
        self.assertIn("supabase_auth_credentials", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_invalid_auth_backend_blocks(self):
        report = evaluate_environment(dict(self.env, HIFIELD_AUTH_BACKEND="unknown"))
        self.assertIn("auth_backend", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_supabase_platform_data_requires_supabase_auth_backend(self):
        env = dict(self.env, HIFIELD_PLATFORM_DATA_BACKEND="supabase",
                   HIFIELD_AUTH_BACKEND="sqlite",
                   SUPABASE_URL="https://project-ref.supabase.co",
                   SUPABASE_SERVICE_ROLE_KEY="server-only-secret")
        report = evaluate_environment(env)
        self.assertIn("shared_supabase_account_identity", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])
        env["HIFIELD_AUTH_BACKEND"] = "supabase"
        report = evaluate_environment(env)
        self.assertNotIn("shared_supabase_account_identity", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_cloud_profile_requires_sqlite_migration_and_worker_attestation(self):
        env = dict(self.env, HIFIELD_SQLITE_MIGRATION_VERIFIED="false",
                   HIFIELD_ORCHESTRATOR_WORKER_DEPLOYED="false")
        report = evaluate_environment(env)
        blocked = {item["name"] for item in report["checks"] if item["status"] == "blocked"}
        self.assertIn("sqlite_migration_verified", blocked)
        self.assertIn("orchestrator_worker_deployed", blocked)

    def test_sqlite_projects_or_render_queue_block_cloud_staging(self):
        report = evaluate_environment(dict(self.env, HIFIELD_PROJECTS_BACKEND="sqlite"))
        self.assertIn("persistent_cloud_backends", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])
        report = evaluate_environment(dict(self.env, HIFIELD_RENDER_QUEUE_BACKEND="sqlite"))
        self.assertIn("persistent_cloud_backends", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_local_media_storage_blocks_production(self):
        report = evaluate_environment(dict(self.env, HIFIELD_MEDIA_STORAGE_BACKEND="local"))
        self.assertIn("private_object_storage_config", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_legacy_s3_uploads_are_disabled_by_default(self):
        report = evaluate_environment(dict(self.env, HIFIELD_USER_UPLOADS_ENABLED="false"))
        blocked = {item["name"] for item in report["checks"] if item["status"] == "blocked"}
        self.assertNotIn("legacy_user_uploads", blocked)
        self.assertNotIn("malware_scanner", blocked)

    def test_legacy_s3_uploads_cannot_be_enabled_with_supabase_metadata(self):
        report = evaluate_environment(dict(self.env, HIFIELD_USER_UPLOADS_ENABLED="true"))
        self.assertIn("legacy_user_uploads", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_scanner_is_required_if_legacy_s3_uploads_are_enabled_outside_cloud_mode(self):
        env = dict(self.env, HIFIELD_USER_UPLOADS_ENABLED="true",
                   HIFIELD_PLATFORM_DATA_BACKEND="sqlite",
                   HIFIELD_AUTH_BACKEND="sqlite",
                   HIFIELD_PROJECTS_BACKEND="sqlite",
                   HIFIELD_RENDER_QUEUE_BACKEND="sqlite",
                   HIFIELD_MEDIA_STORAGE_BACKEND="local",
                   HIFIELD_MALWARE_SCAN_URL="http://scanner.example/scan",
                   HIFIELD_MALWARE_SCAN_TOKEN="")
        report = evaluate_environment(env)
        self.assertIn("malware_scanner", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_reused_auth_and_worker_secret_blocks(self):
        env = dict(self.env, HIFIELD_WORKER_SECRET=self.env["HIFIELD_AUTH_SECRET"])
        report = evaluate_environment(env)
        self.assertIn("secret_separation", [x["name"] for x in report["checks"] if x["status"] == "blocked"])

    def test_wildcard_cors_blocks(self):
        env = dict(self.env, HIFIELD_CORS_ORIGINS="*")
        report = evaluate_environment(env)
        self.assertIn("cors_origins", [x["name"] for x in report["checks"] if x["status"] == "blocked"])

    def test_localhost_cors_blocks(self):
        env = dict(self.env, HIFIELD_CORS_ORIGINS="http://localhost:5173")
        report = evaluate_environment(env)
        self.assertIn("cors_origins", [x["name"] for x in report["checks"] if x["status"] == "blocked"])

    def test_non_tls_redis_blocks(self):
        env = dict(self.env, HIFIELD_REDIS_URL="http://cache.example")
        report = evaluate_environment(env)
        self.assertIn("shared_rate_limit_store", [x["name"] for x in report["checks"] if x["status"] == "blocked"])


if __name__ == "__main__":
    unittest.main()


    def test_missing_render_worker_attestation_blocks_release(self):
        report = evaluate_environment(dict(self.env, HIFIELD_RENDER_WORKER_DEPLOYED="false"))
        self.assertIn("render_worker_deployed", [
            item["name"] for item in report["checks"] if item["status"] == "blocked"
        ])

    def test_missing_generation_provider_credentials_blocks_release(self):
        env = dict(self.env, HIFIELD_API_KEY="", HIFIELD_MODEL="")
        report = evaluate_environment(env)
        blocked = {item["name"] for item in report["checks"] if item["status"] == "blocked"}
        self.assertIn("text_generation_provider", blocked)
        env = dict(self.env, HIFIELD_VIDEO_API_KEY="", HIFIELD_VIDEO_MODEL="")
        report = evaluate_environment(env)
        blocked = {item["name"] for item in report["checks"] if item["status"] == "blocked"}
        self.assertIn("video_generation_provider", blocked)
