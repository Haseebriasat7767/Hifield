"""Production deployment preflight checks.

This checks configuration presence and safe URL/secret shape only. It does not
connect to Supabase, Redis, a malware scanner, or prove infrastructure policies.
A passing result is necessary, never sufficient, for launch.
"""
from __future__ import annotations

import argparse
import json
import os
from typing import Mapping
from urllib.parse import urlsplit


def evaluate_environment(env: Mapping[str, str]) -> dict:
    checks: list[dict[str, str]] = []

    def add(name: str, ok: bool, detail: str) -> None:
        checks.append({"name": name, "status": "pass" if ok else "blocked", "detail": detail})

    auth = env.get("HIFIELD_AUTH_SECRET", "")
    worker = env.get("HIFIELD_WORKER_SECRET", "")
    add("auth_secret", len(auth) >= 32,
        "Authentication secret has the required minimum length." if len(auth) >= 32
        else "Set a unique random HIFIELD_AUTH_SECRET of at least 32 characters.")
    add("worker_secret", len(worker) >= 32,
        "Worker secret has the required minimum length." if len(worker) >= 32
        else "Set a separate random HIFIELD_WORKER_SECRET of at least 32 characters.")
    add("secret_separation", bool(auth and worker and auth != worker),
        "Authentication and worker secrets are distinct." if auth and worker and auth != worker
        else "Authentication and worker secrets must be distinct.")

    auth_backend = env.get("HIFIELD_AUTH_BACKEND", "sqlite").strip().lower()
    add("auth_backend", auth_backend in {"sqlite", "supabase"},
        "Authentication backend is a supported value." if auth_backend in {"sqlite", "supabase"}
        else "Set HIFIELD_AUTH_BACKEND to sqlite or supabase.")
    supabase_url = env.get("SUPABASE_URL", "").strip()
    supabase_key = env.get("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    if auth_backend == "supabase":
        parsed_supabase = urlsplit(supabase_url) if supabase_url else None
        supabase_url_ok = bool(parsed_supabase and parsed_supabase.scheme == "https"
                               and parsed_supabase.hostname and parsed_supabase.hostname.endswith(".supabase.co")
                               and not parsed_supabase.username and not parsed_supabase.password)
        add("supabase_auth_credentials", supabase_url_ok and bool(supabase_key),
            "HTTPS Supabase project URL and backend-only service key are present; verify the key in the secret manager."
            if supabase_url_ok and supabase_key
            else "Set SUPABASE_URL to the project HTTPS endpoint and SUPABASE_SERVICE_ROLE_KEY in the backend secret manager.")

    platform_backend = env.get("HIFIELD_PLATFORM_DATA_BACKEND", "sqlite").strip().lower()
    add("platform_data_backend", platform_backend in {"sqlite", "supabase"},
        "Platform data backend is a supported value." if platform_backend in {"sqlite", "supabase"}
        else "Set HIFIELD_PLATFORM_DATA_BACKEND to sqlite or supabase.")
    if platform_backend == "supabase" and auth_backend != "supabase":
        add("shared_supabase_account_identity", False,
            "Supabase platform data requires HIFIELD_AUTH_BACKEND=supabase so project/job ownership uses durable account IDs.")
    if platform_backend == "supabase":
        add("production_artifact_persistence", auth_backend == "supabase",
            "Production workflow artifacts use the owner-scoped Supabase repository."
            if auth_backend == "supabase"
            else "Production artifacts require the shared Supabase account identity backend.")
        migration_verified = env.get("HIFIELD_SQLITE_MIGRATION_VERIFIED", "").strip().lower() == "true"
        add("sqlite_migration_verified", migration_verified,
            "The operator attests that legacy SQLite data was migrated and reconciled."
            if migration_verified
            else "Set HIFIELD_SQLITE_MIGRATION_VERIFIED=true only after completing and reconciling the SQLite export/backfill/rollback plan.")
        worker_deployed = env.get("HIFIELD_ORCHESTRATOR_WORKER_DEPLOYED", "").strip().lower() == "true"
        add("orchestrator_worker_deployed", worker_deployed,
            "The dedicated Supabase orchestrator worker deployment is attested."
            if worker_deployed
            else "Deploy and verify the dedicated orchestrator worker, then set HIFIELD_ORCHESTRATOR_WORKER_DEPLOYED=true.")
        render_worker_deployed = env.get("HIFIELD_RENDER_WORKER_DEPLOYED", "").strip().lower() == "true"
        add("render_worker_deployed", render_worker_deployed,
            "The dedicated Supabase render worker deployment is attested."
            if render_worker_deployed
            else "Deploy and verify the independent FFmpeg render worker, then set HIFIELD_RENDER_WORKER_DEPLOYED=true.")

    projects_backend = env.get("HIFIELD_PROJECTS_BACKEND", "sqlite").strip().lower()
    render_backend = env.get("HIFIELD_RENDER_QUEUE_BACKEND", "sqlite").strip().lower()
    add("projects_backend", projects_backend in {"sqlite", "supabase"},
        "Project metadata backend is supported." if projects_backend in {"sqlite", "supabase"}
        else "Set HIFIELD_PROJECTS_BACKEND to sqlite or supabase.")
    add("render_queue_backend", render_backend in {"sqlite", "supabase"},
        "Render queue backend is supported." if render_backend in {"sqlite", "supabase"}
        else "Set HIFIELD_RENDER_QUEUE_BACKEND to sqlite or supabase.")
    media_backend = env.get("HIFIELD_MEDIA_STORAGE_BACKEND", "local").strip().lower()
    persistent_backends = (auth_backend == "supabase" and platform_backend == "supabase"
                           and projects_backend == "supabase" and render_backend == "supabase"
                           and media_backend == "supabase")
    add("persistent_cloud_backends", persistent_backends,
        "Identity, projects, metering/jobs, render queue and media use Supabase backends."
        if persistent_backends
        else "Set HIFIELD_AUTH_BACKEND, HIFIELD_PLATFORM_DATA_BACKEND, HIFIELD_PROJECTS_BACKEND, HIFIELD_RENDER_QUEUE_BACKEND and HIFIELD_MEDIA_STORAGE_BACKEND to supabase for durable cloud staging.")

    media_backend_ok = media_backend == "supabase"
    storage_bucket = env.get("HIFIELD_SUPABASE_STORAGE_BUCKET", "hifield-assets").strip()
    parsed_storage_url = urlsplit(supabase_url) if supabase_url else None
    storage_url_ok = bool(parsed_storage_url and parsed_storage_url.scheme == "https"
                           and parsed_storage_url.hostname and parsed_storage_url.hostname.endswith(".supabase.co")
                           and not parsed_storage_url.username and not parsed_storage_url.password)
    add("private_object_storage_config", media_backend_ok and storage_url_ok and bool(supabase_key and storage_bucket),
        "Supabase private media bucket and backend-only service key are configured; verify bucket privacy and quota separately."
        if media_backend_ok and storage_url_ok and supabase_key and storage_bucket
        else "Set HIFIELD_MEDIA_STORAGE_BACKEND=supabase, SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY and HIFIELD_SUPABASE_STORAGE_BUCKET.")

    provider_task_store_ok = (auth_backend == "supabase" and platform_backend == "supabase"
                              and media_backend == "supabase" and storage_url_ok
                              and bool(supabase_key and storage_bucket))
    add("durable_provider_task_and_media_store", provider_task_store_ok,
        "Provider task metadata and generated video objects use the shared Supabase registry and private bucket."
        if provider_task_store_ok
        else "Enable Supabase auth, platform data and private media storage before using cross-worker video recovery.")

    api_key = env.get("HIFIELD_API_KEY", "").strip()
    text_model = env.get("HIFIELD_MODEL", "").strip()
    add("text_generation_provider", bool(api_key and text_model),
        "Text-generation provider credentials and model are configured."
        if api_key and text_model
        else "Set HIFIELD_API_KEY and HIFIELD_MODEL for screenplay and creative generation.")

    video_key = env.get("HIFIELD_VIDEO_API_KEY", "").strip()
    video_model = env.get("HIFIELD_VIDEO_MODEL", "").strip()
    add("video_generation_provider", bool(video_key and video_model),
        "Video provider credentials and model are configured."
        if video_key and video_model
        else "Set HIFIELD_VIDEO_API_KEY and HIFIELD_VIDEO_MODEL for video generation.")

    user_uploads_enabled = env.get("HIFIELD_USER_UPLOADS_ENABLED", "false").strip().lower() == "true"
    legacy_uploads_supported = user_uploads_enabled and platform_backend != "supabase"
    add("legacy_user_uploads", not user_uploads_enabled,
        "Legacy S3 uploads are explicitly disabled; generated media uses the private Supabase media pipeline."
        if not user_uploads_enabled
        else "Legacy S3 uploads are not production-supported with Supabase platform metadata; keep HIFIELD_USER_UPLOADS_ENABLED=false.")

    if user_uploads_enabled and legacy_uploads_supported:
        scanner_url = env.get("HIFIELD_MALWARE_SCAN_URL", "").strip()
        scanner_token = env.get("HIFIELD_MALWARE_SCAN_TOKEN", "").strip()
        parsed = urlsplit(scanner_url) if scanner_url else None
        scanner_https = bool(parsed and parsed.scheme == "https" and parsed.hostname
                             and not parsed.username and not parsed.password)
        add("malware_scanner", scanner_https and bool(scanner_token),
            "HTTPS scanner endpoint and token are configured; independently verify scanner behavior."
            if scanner_https and scanner_token
            else "Set an HTTPS HIFIELD_MALWARE_SCAN_URL and HIFIELD_MALWARE_SCAN_TOKEN.")
    else:
        add("malware_scanner", True,
            "Scanner check is not applicable while the unsupported legacy S3 upload feature is disabled.")

    redis_url = env.get("HIFIELD_REDIS_URL", "").strip()
    redis = urlsplit(redis_url) if redis_url else None
    redis_ok = bool(redis and redis.scheme in {"redis", "rediss"} and redis.hostname)
    add("shared_rate_limit_store", redis_ok,
        "Redis URL is configured; verify TLS, authentication, private networking and availability."
        if redis_ok else "Set HIFIELD_REDIS_URL to a private redis:// or rediss:// endpoint.")

    public_url = env.get("HIFIELD_PUBLIC_BASE_URL", "").strip()
    public = urlsplit(public_url) if public_url else None
    public_ok = bool(public and public.scheme == "https" and public.hostname
                     and not public.username and not public.password)
    add("public_https_origin", public_ok,
        "Canonical HTTPS public origin is configured." if public_ok
        else "Set HIFIELD_PUBLIC_BASE_URL to the canonical HTTPS origin.")

    origins = [item.strip() for item in env.get("HIFIELD_CORS_ORIGINS", "").split(",") if item.strip()]
    cors_ok = bool(origins) and "*" not in origins and all(
        (urlsplit(item).scheme == "https" and bool(urlsplit(item).hostname))
        for item in origins
    )
    add("cors_origins", cors_ok,
        "Explicit HTTPS CORS origins are configured." if cors_ok
        else "Set HIFIELD_CORS_ORIGINS to comma-separated HTTPS origins; wildcard and localhost are not production-safe.")

    blockers = [item for item in checks if item["status"] != "pass"]
    return {
        "format": "hifield_production_preflight_v1",
        "status": "blocked" if blockers else "configuration_present",
        "launch_allowed": False,
        "checks": checks,
        "blocker_count": len(blockers),
        "limitations": [
            "This is a configuration-shape check; it does not contact or authenticate to external services.",
            "It does not verify Supabase bucket privacy, storage quotas/egress, service-role scope, scanner detection quality, Redis health, TLS termination, backups, monitoring or penetration-test results.",
            "A passing preflight is not production approval. A named release owner must complete the deployment and assurance checklist."
        ],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Check Hifield production environment configuration.")
    parser.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = parser.parse_args()
    report = evaluate_environment(os.environ)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print("Hifield production preflight: " + report["status"])
        for item in report["checks"]:
            print(f"[{item['status'].upper()}] {item['name']}: {item['detail']}")
        print("External infrastructure and independent assurance are not verified by this command.")
    return 1 if report["blocker_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
