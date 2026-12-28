# Hifield production deployment and release runbook

## Architecture

The Render Blueprint at the repository root declares four resources in Singapore:
- `hifield-api`: FastAPI API container.
- `hifield-orchestrator-worker`: asynchronous provider-task worker.
- `hifield-render-worker`: isolated FFmpeg render worker.
- `hifield-rate-limit`: private, ephemeral Valkey instance used only for shared rate-limit counters.

Supabase remains the durable source of truth for accounts, production artifacts, provider tasks, render queue state and private media. The Render Key Value instance is not a job queue or source of truth. It may lose counters on restart; this is acceptable for rate limiting only.

The API no longer starts the FFmpeg worker in production when
`HIFIELD_RENDER_WORKER_MODE=external`. Local development retains the embedded
worker default. The application startup lifecycle now initializes project,
commercial, continuity and visual-profile stores before serving traffic; shutdown
stops the embedded render worker and closes Redis.

## Cost and service sizing

The committed Blueprint intentionally provisions compute-backed workers. Current
Render catalog pricing lists the 0.5 CPU / 512 MB service plan at about US$7/month
and the 1 CPU / 2 GB plan at about US$25/month. The orchestrator worker is configured at the smaller 0.5 CPU / 512 MB plan;
the API and FFmpeg render worker are each configured at 1 CPU / 2 GB. The
indicative compute baseline is therefore about US$57/month (US$7 + US$25 +
US$25), before taxes or any optional paid workspace subscription. This is an
indicative baseline, not a quote; actual billing, taxes, region availability
and workspace charges must be confirmed in the Render plan review.
The Key Value plan is free and ephemeral. A free web service is unsuitable for
production because it can spin down and is subject to free-tier limitations.

Do not approve the Render Blueprint until its full resource list and estimated
monthly cost have been reviewed. The current Render workspace has no deployed
services; this file does not create them by itself.

## Required Render secrets

The Blueprint generates distinct `HIFIELD_AUTH_SECRET` and
`HIFIELD_WORKER_SECRET` values in a shared environment group. During first
Blueprint setup, supply the following secret values directly in Render's
Dashboard/Blueprint approval flow; never send them in chat or commit them:

- `SUPABASE_SERVICE_ROLE_KEY` — add to all three services (API, orchestrator,
  render worker) because each uses the backend Supabase client.
- `HIFIELD_API_KEY` and `HIFIELD_MODEL` — API service only.
- `HIFIELD_VIDEO_API_KEY` and `HIFIELD_VIDEO_MODEL` — API and orchestrator
  worker. Choose a provider model slug accepted by the configured adapter.
- `HIFIELD_MESHY_API_KEY` — API service only.
- `HIFIELD_PUBLIC_BASE_URL` — API service, canonical HTTPS API origin.
- `HIFIELD_CORS_ORIGINS` — API service, exact HTTPS Cloudflare Pages/custom
  frontend origin(s), comma-separated, no wildcard.

Provider credentials can be left unconfigured only if the corresponding feature
is deliberately disabled for the initial staging release. Never place
service-role credentials in Vite variables or frontend code.

## Cloudflare Pages frontend

Keep the React/Vite frontend on Cloudflare Pages. Use the repository root as
the build directory, `npm install` as the install command until a committed
lockfile is introduced, `npm run build` as the build command, and `dist` as
the output directory. Configure the Pages build variable
`VITE_HIFIELD_API_URL` to the deployed API's HTTPS origin (no trailing slash).
Set the API's `HIFIELD_CORS_ORIGINS` to the exact Pages domain. The frontend
currently keeps several studio workspaces in browser localStorage; production
users must not assume every browser-local workspace feature is backed up to the
server.

## Staged activation order

1. Review the Render Blueprint plan and approve only after cost and service
   sizing are accepted.
2. Add the required secrets in Render. Do not expose service-role keys to
   Cloudflare Pages.
3. Confirm the Supabase `hifield-assets` bucket is private and that RLS and
   service-role-only RPC grants remain correct. Current Supabase advisor checks
   returned no warning or critical findings at the last audit.
4. Deploy API and both workers. Verify each deploy is live, then exercise
   `/health`, authenticated account registration/login, one queued provider job,
   one render job and cross-worker media retrieval using separate service
   instances.
5. Run SQLite platform-data migration and legacy media inventory against the
   actual backed-up source database and media directory. Resolve missing,
   orphaned, duplicate, wrong-owner and hash-mismatch entries. Verify remote
   object bytes and every rewritten reference before cutover.
6. Keep `HIFIELD_USER_UPLOADS_ENABLED=false`. The legacy user-upload endpoints
   still use S3 presigned uploads and SQLite asset metadata, so they are
   deliberately disabled in Supabase cloud mode. Do not enable them until the
   asset metadata, object storage and scanner workflow have been migrated and
   tested together. Generated Hifield media uses the separate private Supabase
   Storage pipeline.
7. Verify Supabase backups/PITR retention for the selected plan, restore into a
   separate staging target, and rehearse rollback. Confirm rate-limit behavior,
   logs/alerts, provider quotas and storage egress budgets.
8. Only after all evidence is reviewed, set
   `HIFIELD_SQLITE_MIGRATION_VERIFIED=true`. These flags are attestations,
   not setup switches. Never set them just to make preflight pass.
9. Only after both independent worker services are live and their queues have
   completed staging jobs, set `HIFIELD_ORCHESTRATOR_WORKER_DEPLOYED=true`
   and `HIFIELD_RENDER_WORKER_DEPLOYED=true`. Configure
   `HIFIELD_API_KEY` + `HIFIELD_MODEL` and
   `HIFIELD_VIDEO_API_KEY` + `HIFIELD_VIDEO_MODEL` before expecting
   screenplay/video generation to pass release checks.
10. Run `cd engine && python -m app.production_preflight` using a secured
    release environment containing the complete required configuration. A
    passing configuration preflight is necessary but not a substitute for
    staging acceptance, security review, restore test or release owner approval.

## Rollback

- Keep original SQLite database and media backup read-only and available until
  post-cutover acceptance and retention period are complete.
- Do not delete local source media as part of migration.
- Keep old durable references until every dependent artifact is verified.
- If staging fails, disable cloud backend flags for that staging service only
  and restore the previous known-good deployment. Do not switch a live
  production environment back to SQLite without an owner-approved data
  reconciliation plan.

## Current release gate

This Blueprint and container are deployment configuration, not proof of
production readiness. No Render resources are currently deployed, no live
SQLite/media migration has been performed, and no malware scanner credentials
or production provider secrets have been supplied. The preflight migration and
worker attestation flags deliberately remain false. Production launch is
blocked until the steps above are completed and recorded.
