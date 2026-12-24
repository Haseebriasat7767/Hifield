# Supabase render queue

Hifield can use PostgreSQL for durable render-job state and atomic worker claims
by setting `HIFIELD_RENDER_QUEUE_BACKEND=supabase`. The default remains
`sqlite` for local development.

## Cloud prerequisites

- Apply `supabase/migrations/20261224110000_create_hifield_postgres_schema.sql`.
- Apply `supabase/migrations/20261224130000_add_render_queue_leases.sql`.
- Set `SUPABASE_URL` and the backend-only `SUPABASE_SERVICE_ROLE_KEY`.
- Set `HIFIELD_RENDER_QUEUE_BACKEND=supabase`.
- Keep the service-role key out of frontend build variables and browser code.

## Worker safety

The `claim_hifield_render_job` Postgres function uses row locking with
`FOR UPDATE SKIP LOCKED`, so concurrent workers do not claim the same queued
job. Claims carry a random lease token and expiry. Expired jobs can be reclaimed
up to the configured retry limit; exhausted jobs are marked failed. Updates
from workers whose lease token has been replaced are rejected.

The default lease is 3,900 seconds and is automatically set to at least the
configured render timeout plus 60 seconds. The worker loop survives stale-lease
rejections.

## Deployment boundary

This migrates queue metadata, not render execution storage. The current FFmpeg
worker still reads local `/media/` files and writes outputs to its local media
directory. Do not scale to multiple Render instances or treat the whole render
pipeline as horizontally scalable until media inputs and outputs are moved to
shared private object storage and the application has a dedicated worker
deployment. Keep SQLite mode for a single-host local setup.
