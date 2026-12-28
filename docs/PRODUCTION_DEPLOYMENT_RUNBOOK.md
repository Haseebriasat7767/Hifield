# Hifield free-tier preview deployment

## Cost target

This configuration targets **US$0/month in platform hosting charges**. It is a
development/preview deployment, not a production SLA.

- Cloudflare Pages: host the static React/Vite frontend on its free tier.
- Render: one Free web service for the FastAPI API (512 MB RAM). It sleeps
  after 15 minutes without inbound traffic, cold starts can take about a minute,
  and its local filesystem is ephemeral.
- Supabase Free: durable Postgres, Auth and private Storage. Current included
  limits are 500 MB database, 1 GB file storage and 5 GB egress. Free projects
  can be paused after a week of low activity.
- No Render background workers, paid compute, persistent disks, Redis or
  paid workspace plan are provisioned by this Blueprint.

Official plan limitations:
- Render: https://render.com/docs/free
- Supabase: https://supabase.com/pricing
- Cloudflare: https://developers.cloudflare.com/workers/platform/pricing/

## Important functional limits

The API runs the FFmpeg render worker in-process to avoid a paid Render worker.
This is suitable only for short, low-resolution experiments; a 512 MB service
can restart or run out of memory during larger renders. Do not use local files
as durable storage. Generated media must use the private Supabase Storage
bucket.

The dedicated orchestrator worker is not included because Render does not
offer free background-worker instances. Queued asynchronous provider workflows
that depend on that worker will not run automatically in this preview. This
Blueprint does not claim end-to-end AI film generation is production-ready.
A future free-compatible orchestrator would need a supported serverless/cron
execution design with bounded jobs and reliable lease recovery.

The free API sleeps after inactivity, so the first request may be slow. Supabase
Free has quota and inactivity-pause limits. Video-generation provider calls
(Replicate, text/image/video models, voice services, etc.) may still charge
separately; this $0 target covers hosting only, not third-party AI credits.

## Render configuration

1. Connect the GitHub repository and select the Blueprint at `render.yaml`.
2. Review the plan: it must show only one Free web service. Do not approve any
   plan that lists paid resources.
3. Add secrets in Render's dashboard, never in chat or Git:
   - `SUPABASE_SERVICE_ROLE_KEY`
   - `HIFIELD_PUBLIC_BASE_URL`
   - `HIFIELD_CORS_ORIGINS`
   - `HIFIELD_API_KEY` and `HIFIELD_MODEL` for text generation
   - `HIFIELD_VIDEO_API_KEY` and `HIFIELD_VIDEO_MODEL` for video generation
   - `HIFIELD_MESHY_API_KEY` only if that feature is enabled
4. Leave provider features disabled until the matching provider credentials
   and model identifiers are configured.
5. Keep `HIFIELD_USER_UPLOADS_ENABLED=false`. Legacy S3 upload endpoints are
   not supported by the Supabase metadata backend.
6. Keep both worker attestation flags and
   `HIFIELD_SQLITE_MIGRATION_VERIFIED` false. Do not use a preflight override
   to claim production readiness.

## Cloudflare Pages frontend

- Build command: `npm install && npm run build`
- Output directory: `dist`
- Build variable: `VITE_HIFIELD_API_URL` = the Render API HTTPS origin.
- Set `HIFIELD_CORS_ORIGINS` on Render to the exact Cloudflare Pages HTTPS
  origin(s), comma-separated.

## Production upgrade path

When funding becomes available, move to separately deployed API,
orchestrator and FFmpeg workers, a persistent queue/rate-limit service,
backups/restore, monitoring and a full staging acceptance test. Migrate any
legacy SQLite data and media from a backed-up source before changing migration
attestations. No migration is performed by this Blueprint.
