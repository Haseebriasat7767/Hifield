# Supabase application integration status

The cloud schema and private storage bucket are provisioned. FastAPI project
catalog and render queue operations still default to local SQLite.

The app.supabase_database module now backs the project API routes when
HIFIELD_PROJECTS_BACKEND=supabase: project CRUD, assets, workspace data, and
continuity facts. Every route obtains owner_id from the authenticated API
session; middleware also verifies project ownership before project-scoped
requests. SQLite remains the default when the setting is omitted or set to
sqlite. The account/auth database and other platform job/usage stores remain SQLite. The render queue now also has an opt-in Supabase/PostgreSQL backend controlled separately by HIFIELD_RENDER_QUEUE_BACKEND.

## Security contract

- Supply the authenticated Hifield account ID as owner_id on every operation.
- Project, asset, and continuity reads/writes include owner filters.
- Asset and continuity creation verifies project ownership first.
- Keep SUPABASE_SERVICE_ROLE_KEY exclusively in backend secret storage.
- Do not enable browser access or add broad Data API grants as a shortcut.

## Enablement

Set HIFIELD_PROJECTS_BACKEND=supabase together with SUPABASE_URL and the
server-only SUPABASE_SERVICE_ROLE_KEY in the backend environment. Do not set
these values in frontend build variables. The cloud project tables must exist
before enabling the setting. The default remains sqlite.

## Deployment gate

Do not treat the entire application as cloud-persistent yet: authentication
and platform usage/jobs still use SQLite. The render queue can persist state in
PostgreSQL with atomic worker leases, but FFmpeg inputs/outputs still use local
media files. Multi-instance rendering therefore remains unsafe until media is
moved to shared private object storage and workers are separated from web
instances. Staging smoke tests and the separate auth/platform database
migration remain outstanding.
