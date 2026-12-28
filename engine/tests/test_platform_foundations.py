import unittest
import sqlite3
import tempfile
import types
from pathlib import Path
from unittest.mock import patch
from app import platform_services, main as main_app
from app.platform_services import _hash_password, _verify_password, choose_route, estimate_cost, storage_upload_intent, StorageUploadComplete, complete_storage_upload, list_storage_assets, RefreshRequest, refresh_access_token, _issue_refresh_token
from fastapi import HTTPException
from app.provider_gateway import candidates, retryable_status
class PlatformFoundationTests(unittest.TestCase):
    def test_password_hash_is_salted_and_verifiable(self):
        a=_hash_password("correct horse battery staple"); b=_hash_password("correct horse battery staple")
        self.assertNotEqual(a,b); self.assertTrue(_verify_password("correct horse battery staple",a)); self.assertFalse(_verify_password("wrong password",a))
    def test_password_minimum_length(self):
        with self.assertRaises(ValueError): _hash_password("short")
    def test_cloud_platform_data_requires_supabase_auth_and_server_credentials(self):
        from types import SimpleNamespace
        with patch.object(platform_services, "settings", SimpleNamespace(
            platform_data_backend="supabase", auth_backend="sqlite",
            supabase_url="https://project-ref.supabase.co",
            supabase_service_role_key="server-only",
        )):
            with self.assertRaises(HTTPException) as blocked:
                platform_services._supabase_platform_data_enabled()
            self.assertEqual(blocked.exception.status_code, 503)
        with patch.object(platform_services, "settings", SimpleNamespace(
            platform_data_backend="supabase", auth_backend="supabase",
            supabase_url="", supabase_service_role_key="",
        )):
            with self.assertRaises(HTTPException) as blocked:
                platform_services._supabase_platform_data_enabled()
            self.assertEqual(blocked.exception.status_code, 503)
        with patch.object(platform_services, "settings", SimpleNamespace(
            platform_data_backend="supabase", auth_backend="supabase",
            supabase_url="https://project-ref.supabase.co",
            supabase_service_role_key="server-only",
        )):
            self.assertTrue(platform_services._supabase_platform_data_enabled())

    def test_pricing_defaults_to_zero_without_rate(self):
        cost,rate=estimate_cost("test","missing-model",12,"tokens"); self.assertEqual((cost,rate),(0,0))
    def test_route_shape_is_provider_independent(self):
        import os
        previous=os.environ.get("HIFIELD_MODEL_ROUTES")
        try:
            os.environ["HIFIELD_MODEL_ROUTES"] = '{"unit-test-task":{"candidates":[{"provider":"openai_compatible","model":"test-model"}]}}'
            route=choose_route("unit-test-task"); self.assertIn("primary",route); self.assertIn("fallbacks",route)
        finally:
            if previous is None: os.environ.pop("HIFIELD_MODEL_ROUTES",None)
            else: os.environ["HIFIELD_MODEL_ROUTES"]=previous
    def test_image_route_filters_unsupported_adapters_and_deduplicates(self):
        import os
        previous=os.environ.get("HIFIELD_MODEL_ROUTES")
        try:
            os.environ["HIFIELD_MODEL_ROUTES"]='{"image":{"candidates":[{"provider":"unsupported","model":"x"},{"provider":"openai_compatible","model":"img-a"},{"provider":"openai_compatible","model":"img-a"}]}}'
            route=candidates("image","openai_compatible","img-default",{"openai_compatible"})
            self.assertEqual([x["model"] for x in route],["img-a","img-default"])
        finally:
            if previous is None: os.environ.pop("HIFIELD_MODEL_ROUTES",None)
            else: os.environ["HIFIELD_MODEL_ROUTES"]=previous
    def test_platform_initializes_repair_task_table(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database):
                platform_services.init_platform()
            with sqlite3.connect(database) as conn:
                names = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            self.assertIn("plan_repair_tasks", names)
            self.assertIn("plan_dialogue_animations", names)
            self.assertIn("plan_dialogue_acting", names)
            self.assertIn("auth_sessions", names)
            self.assertIn("auth_refresh_tokens", names)
            self.assertIn("storage_assets", names)
            self.assertIn("security_audit_events", names)
            self.assertIn("plan_audio_visual_sync", names)
            with sqlite3.connect(database) as conn:
                columns = {row[1] for row in conn.execute("PRAGMA table_info(plan_audio_visual_sync)")}
            self.assertTrue({"status", "approved_by", "approval_note"}.issubset(columns))

    def test_security_audit_events_are_append_only(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.execute(
                        "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) "
                        "VALUES(?,?,?,?,?,?,?)",
                        ("event-1", "tenant-a", "test.event", "test", None, 1, "{}"),
                    )
                with sqlite3.connect(database) as conn:
                    with self.assertRaises(sqlite3.IntegrityError):
                        conn.execute("UPDATE security_audit_events SET action='tampered' WHERE id='event-1'")
                    with self.assertRaises(sqlite3.IntegrityError):
                        conn.execute("DELETE FROM security_audit_events WHERE id='event-1'")

    def test_access_sessions_can_be_revoked_individually_and_account_wide(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database), patch.object(
                platform_services, "TOKEN_SECRET", "test-secret-that-is-at-least-32-characters"
            ):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.execute(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        ("tenant-a", "a@example.test", "unused", 1, "user"),
                    )
                token_a = platform_services._token("tenant-a")
                token_b = platform_services._token("tenant-a")
                user_a = platform_services.current_user("Bearer " + token_a)
                self.assertEqual(user_a["id"], "tenant-a")
                platform_services.logout(user_a)
                with self.assertRaises(HTTPException):
                    platform_services.current_user("Bearer " + token_a)
                active_user = platform_services.current_user("Bearer " + token_b)
                self.assertEqual(active_user["id"], "tenant-a")
                sessions = platform_services.list_auth_sessions(active_user)["sessions"]
                self.assertEqual(len(sessions), 1)
                self.assertTrue(sessions[0]["current"])
                token_c = platform_services._token("tenant-a")
                session_c = platform_services.current_user("Bearer " + token_c)["_session_id"]
                platform_services.revoke_auth_session(session_c, active_user)
                with self.assertRaises(HTTPException):
                    platform_services.current_user("Bearer " + token_c)
                platform_services.revoke_all_sessions(
                    platform_services.current_user("Bearer " + token_b)
                )
                with self.assertRaises(HTTPException):
                    platform_services.current_user("Bearer " + token_b)

                with sqlite3.connect(database) as conn:
                    actions = [row[0] for row in conn.execute(
                        "SELECT action FROM security_audit_events ORDER BY created_at"
                    )]
                self.assertIn("session.created", actions)
                self.assertIn("session.family_revoked", actions)
                self.assertIn("sessions.revoked_all", actions)

    def test_refresh_tokens_rotate_and_replay_revokes_the_family(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database), patch.object(
                platform_services, "TOKEN_SECRET", "test-secret-that-is-at-least-32-characters"
            ):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.execute(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        ("tenant-a", "a@example.test", "unused", 1, "user"),
                    )
                original, _ = _issue_refresh_token("tenant-a")
                rotated = refresh_access_token(RefreshRequest(refresh_token=original))
                active_user = platform_services.current_user("Bearer " + rotated["access_token"])
                self.assertEqual(active_user["id"], "tenant-a")
                self.assertNotEqual(rotated["refresh_token"], original)
                with self.assertRaises(HTTPException) as replay:
                    refresh_access_token(RefreshRequest(refresh_token=original))
                self.assertEqual(replay.exception.status_code, 401)
                with self.assertRaises(HTTPException):
                    platform_services.current_user("Bearer " + rotated["access_token"])

    def test_security_audit_history_is_tenant_scoped_and_bounded(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.executemany(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        [
                            ("tenant-a", "a@example.test", "unused", 1, "user"),
                            ("tenant-b", "b@example.test", "unused", 1, "user"),
                        ],
                    )
                    conn.executemany(
                        "INSERT INTO security_audit_events(id,actor_user_id,action,resource_type,resource_id,created_at,metadata_json) "
                        "VALUES(?,?,?,?,?,?,?)",
                        [
                            ("a-1", "tenant-a", "session.created", "auth_session", "s1", 10, "{}"),
                            ("a-2", "tenant-a", "session.revoked", "auth_session", "s2", 20, "{}"),
                            ("b-1", "tenant-b", "session.created", "auth_session", "s3", 30, "{}"),
                        ],
                    )
                page = platform_services.list_security_audit_events(
                    limit=1, user={"id": "tenant-a"}
                )
                self.assertEqual([event["id"] for event in page["events"]], ["a-2"])
                self.assertEqual(page["next_before"], 20)
                older = platform_services.list_security_audit_events(
                    limit=10, before=20, user={"id": "tenant-a"}
                )
                self.assertEqual([event["id"] for event in older["events"]], ["a-1"])
                self.assertEqual(
                    len(platform_services.list_security_audit_events(
                        limit=1000, user={"id": "tenant-a"}
                    )["events"]),
                    2,
                )

    def test_upload_asset_registry_is_account_scoped_and_waits_for_scan(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            fake_client = types.SimpleNamespace(
                generate_presigned_url=lambda *args, **kwargs: "https://storage.example/upload",
                head_object=lambda **kwargs: {
                    "ContentLength": 2048,
                    "ContentType": "image/png",
                    "ServerSideEncryption": "AES256",
                },
                get_object=lambda **kwargs: {
                    "Body": types.SimpleNamespace(
                        read=lambda size: b"\x89PNG\r\n\x1a\n" + b"x" * 4088
                    )
                },
            )
            fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: fake_client)
            with patch.object(platform_services, "DB", database), patch.dict(
                "os.environ", {"HIFIELD_S3_BUCKET": "private-bucket", "AWS_REGION": "us-east-1", "HIFIELD_USER_UPLOADS_ENABLED": "true", "HIFIELD_PLATFORM_DATA_BACKEND": "sqlite"}
            ), patch.dict("sys.modules", {"boto3": fake_boto3}):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.executemany(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        [
                            ("tenant-a", "a@example.test", "unused", 1, "user"),
                            ("tenant-b", "b@example.test", "unused", 1, "user"),
                        ],
                    )
                user_a = {"id": "tenant-a"}
                user_b = {"id": "tenant-b"}
                intent = storage_upload_intent(
                    {"filename": "frame.png", "content_type": "image/png", "size_bytes": 2048},
                    user_a,
                )
                self.assertEqual(list_storage_assets(user_b)["assets"], [])
                with self.assertRaises(HTTPException) as denied:
                    complete_storage_upload(
                        StorageUploadComplete(asset_id=intent["asset_id"]), user_b
                    )
                self.assertEqual(denied.exception.status_code, 404)
                completed = complete_storage_upload(
                    StorageUploadComplete(asset_id=intent["asset_id"]), user_a
                )
                self.assertEqual(completed["status"], "pending_scan")
                self.assertFalse(completed["available"])
                self.assertEqual(list_storage_assets(user_a)["assets"][0]["status"], "pending_scan")

    def test_upload_signature_validation_rejects_mime_spoofing(self):
        cases = [
            ("image/png", b"\x89PNG\r\n\x1a\nrest", True),
            ("image/png", b"<html>not an image", False),
            ("image/jpeg", b"\xff\xd8\xffrest", True),
            ("image/webp", b"RIFF1234WEBPrest", True),
            ("video/mp4", b"0000ftypisom", True),
            ("video/webm", b"\x1a\x45\xdf\xa3rest", True),
            ("model/gltf-binary", b"glTFrest", True),
            ("audio/ogg", b"OggSrest", True),
            ("application/json", b' {"ok":true}', True),
            ("application/json", b"<script>", False),
            ("application/octet-stream", b"arbitrary bytes", False),
            ("image/png", b"", False),
        ]
        for content_type, prefix, expected in cases:
            with self.subTest(content_type=content_type, prefix=prefix):
                self.assertEqual(
                    platform_services.upload_signature_matches(content_type, prefix),
                    expected,
                )

    def test_upload_intent_rejects_unsafe_names_types_and_sizes(self):
        import os
        cases = [
            {"filename": "../private.png", "content_type": "image/png", "size_bytes": 1024},
            {"filename": "bad\\name.png", "content_type": "image/png", "size_bytes": 1024},
            {"filename": "payload.svg", "content_type": "image/svg+xml", "size_bytes": 1024},
            {"filename": "large.mp4", "content_type": "video/mp4", "size_bytes": 50 * 1024 * 1024 + 1},
            {"filename": "empty.mp4", "content_type": "video/mp4", "size_bytes": 0},
            {"filename": "bool.png", "content_type": "image/png", "size_bytes": True},
        ]
        with patch.dict(os.environ, {"HIFIELD_S3_BUCKET": "private-test-bucket", "HIFIELD_USER_UPLOADS_ENABLED": "true", "HIFIELD_PLATFORM_DATA_BACKEND": "sqlite"}):
            for payload in cases:
                with self.subTest(payload=payload):
                    with self.assertRaises(HTTPException) as caught:
                        storage_upload_intent(payload, {"id": "tenant-a"})
                    self.assertEqual(caught.exception.status_code, 422)

    def test_provider_jobs_are_owner_scoped_for_status_and_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database):
                platform_services.init_platform()
                now = 100
                with platform_services.db() as conn:
                    conn.executemany(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        [("tenant-a", "a@example.test", "unused", now, "user"),
                         ("tenant-b", "b@example.test", "unused", now, "user")],
                    )
                    conn.executemany(
                        "INSERT INTO jobs(id,user_id,kind,payload,status,created_at,updated_at) VALUES(?,?,?,?,?,?,?)",
                        [("job-a", "tenant-a", "provider_video", '{"prompt":"private A"}', "queued", now, now),
                         ("job-b", "tenant-b", "provider_video", '{"prompt":"private B"}', "queued", now, now)],
                    )
                own = platform_services.job_status("job-a", {"id": "tenant-a"})
                self.assertEqual(own["payload"]["prompt"], "private A")
                with self.assertRaises(HTTPException) as denied:
                    platform_services.job_status("job-b", {"id": "tenant-a"})
                self.assertEqual(denied.exception.status_code, 404)
                self.assertEqual(
                    platform_services.worker_queue_status({"id": "tenant-a"})["jobs"],
                    [{"kind": "provider_video", "status": "queued", "count": 1}],
                )

    def test_meshy_provider_generation_and_rig_tasks_are_account_scoped(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            with patch.object(platform_services, "DB", database):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.execute(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        ("tenant-b", "b@example.test", "unused", 1, "user"),
                    )
                    conn.execute(
                        "INSERT INTO character_reconstruction_generations"
                        "(id,user_id,brief_id,provider_task_id,model,status,generation_json,created_at,updated_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        ("gen-b", "tenant-b", "brief-b", "provider-b", "meshy", "queued", "{}", 1, 1),
                    )
                    conn.execute(
                        "INSERT INTO character_rig_generations"
                        "(id,user_id,generation_id,provider_task_id,status,generation_json,created_at,updated_at) "
                        "VALUES(?,?,?,?,?,?,?,?)",
                        ("rig-b", "tenant-b", "gen-b", "rig-provider-b", "queued", "{}", 1, 1),
                    )
                for operation, resource_id in [
                    (platform_services.get_character_3d_generation, "gen-b"),
                    (platform_services.get_character_rigging, "rig-b"),
                ]:
                    with self.subTest(resource=resource_id):
                        with self.assertRaises(HTTPException) as denied:
                            operation(resource_id, {"id": "tenant-a"})
                        self.assertEqual(denied.exception.status_code, 404)

    def test_provider_orchestration_rejects_foreign_project_before_queueing(self):
        from app.platform_services import OrchestratorRequest, orchestrate_production
        request = OrchestratorRequest(
            project_id="project-b",
            scenes=[{"scene_id": "scene-1", "scene_text": "A character enters a quiet room and looks around."}],
        )
        with patch("app.projects.project_owned_by", return_value=False):
            with self.assertRaises(HTTPException) as denied:
                orchestrate_production(request, {"id": "tenant-a"})
        self.assertEqual(denied.exception.status_code, 404)

    def test_clean_scanner_verdict_requires_parser_and_sha256(self):
        import io
        import json
        from unittest.mock import patch
        response = io.BytesIO(json.dumps({"verdict": "clean"}).encode())
        with patch.dict("os.environ", {
            "HIFIELD_MALWARE_SCAN_URL": "https://scanner.example.test/scan",
            "HIFIELD_MALWARE_SCAN_TOKEN": "test-token",
            "HIFIELD_S3_BUCKET": "private-bucket",
        }), patch("urllib.request.urlopen", return_value=response):
            with self.assertRaises(HTTPException) as denied:
                platform_services._scan_storage_asset({
                    "id": "asset-a", "object_key": "users/a/a.png",
                    "content_type": "image/png", "size_bytes": 10,
                })
        self.assertEqual(denied.exception.status_code, 503)

    def test_clean_scanner_verdict_accepts_parser_validated_digest(self):
        import io
        import json
        from unittest.mock import patch
        response = io.BytesIO(json.dumps({
            "verdict": "clean", "format_valid": True,
            "parser": "png-decoder", "scanned_sha256": "a" * 64,
        }).encode())
        with patch.dict("os.environ", {
            "HIFIELD_MALWARE_SCAN_URL": "https://scanner.example.test/scan",
            "HIFIELD_MALWARE_SCAN_TOKEN": "test-token",
            "HIFIELD_S3_BUCKET": "private-bucket",
        }), patch("urllib.request.urlopen", return_value=response):
            verdict = platform_services._scan_storage_asset({
                "id": "asset-a", "object_key": "users/a/a.png",
                "content_type": "image/png", "size_bytes": 10,
            })
        self.assertEqual(verdict, "clean")

    def test_storage_retention_includes_stale_scan_and_quarantine_states(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            deleted_objects = []
            fake_client = types.SimpleNamespace(
                delete_object=lambda **kwargs: deleted_objects.append(kwargs["Key"])
            )
            fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: fake_client)
            now = 3_000_000
            with patch.object(platform_services, "DB", database), patch.dict(
                "os.environ", {"HIFIELD_S3_BUCKET": "private-bucket", "AWS_REGION": "us-east-1"}
            ), patch.dict("sys.modules", {"boto3": fake_boto3}):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.execute(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        ("tenant-a", "a@example.test", "unused", 1, "user"),
                    )
                    conn.executemany(
                        "INSERT INTO storage_assets(id,user_id,object_key,filename,content_type,size_bytes,status,created_at,uploaded_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        [("stale-scan", "tenant-a", "users/a/stale.png", "stale.png", "image/png", 10, "pending_scan", now-15*86400, now-15*86400),
                         ("old-quarantine", "tenant-a", "users/a/bad.png", "bad.png", "image/png", 10, "quarantined", now-31*86400, now-31*86400),
                         ("stale-delete", "tenant-a", "users/a/retry.png", "retry.png", "image/png", 10, "deleting", now-20*86400, now-2*3600)],
                    )
                    conn.execute(
                        "UPDATE storage_assets SET cleanup_previous_status='pending_scan' WHERE id='stale-delete'"
                    )
                result = platform_services.cleanup_abandoned_storage_assets({"id": "tenant-a"}, now)
                self.assertEqual(result["deleted_count"], 3)
                self.assertEqual(set(deleted_objects), {
                    "users/a/stale.png", "users/a/bad.png", "users/a/retry.png"
                })

    def test_upload_intent_route_is_bound_to_upload_intent_handler(self):
        route = next(
            item for item in platform_services.router.routes
            if getattr(item, "path", None) == "/api/v1/platform/storage/upload-intent"
        )
        self.assertEqual(route.endpoint.__name__, "storage_upload_intent")

    def test_project_visual_and_analysis_routes_are_denied_cross_tenant(self):
        import asyncio
        from starlette.requests import Request
        paths = [
            "/api/v1/projects/project-b/visual-profiles",
            "/api/v1/projects/project-b/visual-checks",
            "/api/v1/projects/project-b/temporal-continuity/evaluate",
            "/api/v1/projects/project-b/motion-tracking/reports",
            "/api/v1/projects/project-b/camera-path/solve",
        ]
        with patch.object(main_app, "current_user", return_value={"id": "tenant-a"}), patch.object(
            main_app, "project_owned_by", return_value=False
        ):
            for path in paths:
                with self.subTest(path=path):
                    scope = {
                        "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1",
                        "method": "GET", "scheme": "http", "path": path,
                        "raw_path": path.encode(), "query_string": b"",
                        "headers": [(b"authorization", b"Bearer test")],
                        "client": ("testclient", 123), "server": ("testserver", 80),
                    }
                    request = Request(scope)
                    called = False
                    async def downstream(_request):
                        nonlocal called
                        called = True
                        from starlette.responses import Response
                        return Response("ok")
                    response = asyncio.run(main_app.enforce_security_boundaries(request, downstream))
                    self.assertEqual(response.status_code, 404)
                    self.assertFalse(called)

    def test_abandoned_upload_cleanup_is_owner_scoped_and_preserves_scan_queue(self):
        with tempfile.TemporaryDirectory() as folder:
            database = Path(folder) / "platform.sqlite3"
            deleted_objects = []
            fake_client = types.SimpleNamespace(
                delete_object=lambda **kwargs: deleted_objects.append(kwargs["Key"])
            )
            fake_boto3 = types.SimpleNamespace(client=lambda *args, **kwargs: fake_client)
            now = 2_000_000
            with patch.object(platform_services, "DB", database), patch.dict(
                "os.environ", {"HIFIELD_S3_BUCKET": "private-bucket", "AWS_REGION": "us-east-1"}
            ), patch.dict("sys.modules", {"boto3": fake_boto3}):
                platform_services.init_platform()
                with platform_services.db() as conn:
                    conn.executemany(
                        "INSERT INTO users(id,email,password_hash,created_at,role) VALUES(?,?,?,?,?)",
                        [("tenant-a", "a@example.test", "unused", 1, "user"),
                         ("tenant-b", "b@example.test", "unused", 1, "user")],
                    )
                    conn.executemany(
                        "INSERT INTO storage_assets(id,user_id,object_key,filename,content_type,size_bytes,status,created_at,uploaded_at) "
                        "VALUES(?,?,?,?,?,?,?,?,?)",
                        [("old-a", "tenant-a", "users/a/old.png", "old.png", "image/png", 10, "pending_upload", now-90000, None),
                         ("old-b", "tenant-b", "users/b/old.png", "old.png", "image/png", 10, "pending_upload", now-90000, None),
                         ("scan-a", "tenant-a", "users/a/scan.png", "scan.png", "image/png", 10, "pending_scan", now-90000, now-80000),
                         ("fresh-a", "tenant-a", "users/a/fresh.png", "fresh.png", "image/png", 10, "pending_upload", now-60, None)],
                    )
                result = platform_services.cleanup_abandoned_storage_assets({"id": "tenant-a"}, now)
                self.assertEqual(result["deleted_count"], 1)
                self.assertEqual(deleted_objects, ["users/a/old.png"])
                with platform_services.db() as conn:
                    remaining = {row["id"] for row in conn.execute("SELECT id FROM storage_assets")}
                self.assertEqual(remaining, {"old-b", "scan-a", "fresh-a"})

    def test_shared_redis_rate_limit_interprets_atomic_allow_result(self):
        import asyncio
        class FakeRedis:
            def __init__(self, result):
                self.result = result
                self.calls = []
            async def eval(self, *args):
                self.calls.append(args)
                return self.result
        async def run_case(result):
            fake = FakeRedis(result)
            with patch.dict("os.environ", {"HIFIELD_REDIS_URL": "redis://test"}), patch.object(
                main_app, "_RATE_REDIS", fake
            ), patch.object(main_app, "_RATE_REDIS_ERROR", None):
                exceeded = await main_app._distributed_rate_limit_exceeded(
                    "tenant-a", "auth/login", 10
                )
            self.assertEqual(len(fake.calls), 1)
            return exceeded
        self.assertTrue(asyncio.run(run_case(0)))
        self.assertFalse(asyncio.run(run_case(1)))

    def test_retry_policy_is_limited_to_transient_statuses(self):
        self.assertTrue(retryable_status(429))
        self.assertTrue(retryable_status(503))
        self.assertFalse(retryable_status(401))
        self.assertFalse(retryable_status(400))
if __name__=="__main__": unittest.main()
