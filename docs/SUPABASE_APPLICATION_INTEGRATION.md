# Supabase application integration status

The cloud schema and private storage bucket are provisioned. FastAPI project
catalog and render queue operations still default to local SQLite.

The app.supabase_database module is the first owner-scoped cloud repository
adapter for projects, assets, and continuity facts. It is intentionally not
wired into API routes yet: authenticated identity propagation and the
PostgreSQL render-queue claim/lease transaction must be completed and tested
before enabling Supabase as a deployed application backend.

## Security contract

- Supply the authenticated Hifield account ID as owner_id on every operation.
- Project, asset, and continuity reads/writes include owner filters.
- Asset and continuity creation verifies project ownership first.
- Keep SUPABASE_SERVICE_ROLE_KEY exclusively in backend secret storage.
- Do not enable browser access or add broad Data API grants as a shortcut.

## Deployment gate

Keep SQLite as the application backend until route integration, worker queue
concurrency design, migration tests, and staging smoke tests are complete.
