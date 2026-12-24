# Supabase platform data backend

Hifield can persist usage metering and the authenticated API worker queue in Supabase Postgres instead of the local SQLite platform database.

## Environment

Set these backend-only variables in the Render service environment:

- `HIFIELD_AUTH_BACKEND=supabase`
- `HIFIELD_PLATFORM_DATA_BACKEND=supabase`
- `HIFIELD_PROJECTS_BACKEND=supabase`
- `HIFIELD_RENDER_QUEUE_BACKEND=supabase`
- `HIFIELD_MEDIA_STORAGE_BACKEND=supabase`
- `SUPABASE_URL`
- `SUPABASE_SERVICE_ROLE_KEY`
- `HIFIELD_AUTH_SECRET`
- `HIFIELD_WORKER_SECRET`

The auth backend must also be Supabase-backed so the account IDs used for ownership checks remain durable across backend restarts and instances. The project repository, render queue and media-storage adapters must be switched to their Supabase modes together; the production preflight now blocks a mixed SQLite/cloud configuration. Never put the service-role key or either Hifield secret in Vite/Cloudflare frontend variables.

## Tables and worker behavior

Migration `20261224180000_create_hifield_platform_data.sql` creates:

- `hifield_platform_usage`: owner-scoped usage and cost/credit events.
- `hifield_platform_jobs`: owner-scoped API jobs, payloads, attempts, results and lease state.

RLS is enabled and browser roles have no table privileges or policies. The backend service role is the only intended database client.

Worker claiming uses `FOR UPDATE SKIP LOCKED` in a Postgres RPC, reclaims expired API-worker leases, and returns one job with a fresh lease token. Completion and failure require the current unexpired lease token. Retry attempts remain bounded at three, matching the existing SQLite worker API. The special `orchestrator_shot` jobs are intentionally excluded because that separate local worker has a different execution lifecycle.

Public job status responses omit the lease token. Usage summaries are aggregated in Postgres and filtered by the authenticated user ID.

## Activation

1. Apply the platform-data migration.
2. Set the variables above in the backend secret manager.
3. Keep both backends on SQLite until all backend credentials and migrations are confirmed.
4. Deploy with both Supabase backend flags enabled together.
5. Verify usage recording/summary, job enqueue/status, worker claim, lease-fenced completion, retry and failure paths.

This does not yet migrate every specialized production-planning table or the separate shot-generation worker queue. Hifield must not be scaled horizontally until those remaining SQLite dependencies and shared render media lifecycle are migrated.
