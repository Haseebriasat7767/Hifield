# Cloudflare Pages deployment (frontend)

This runbook configures the Hifield React/Vite frontend on Cloudflare Pages. It does not deploy the FastAPI engine, migrate SQLite, provision persistent media storage, or make Hifield production-ready.

## Connect the repository

1. In the Cloudflare dashboard, open **Workers & Pages** and create a Pages project using the connected GitHub account.
2. Select `Haseebriasat7767/Hifield` and the production branch (`main`).
3. Use these build settings:
   - Framework preset: **Vite** (or **None** if Vite is not listed)
   - Build command: `npm run build`
   - Build output directory: `dist`
   - Root directory: `/`
4. Save and deploy. Cloudflare Pages should build the static frontend from the repository.

## Environment variables

Set frontend variables in **Settings → Environment variables** only after the frontend's API base URL is confirmed. Never put provider API keys, database credentials, auth secrets, or server-only tokens in `VITE_*` variables: Vite embeds these values into public browser assets.

The application still depends on a separately hosted FastAPI engine for server-side generation, authenticated APIs and media. Supabase migrations and opt-in adapters now exist for project metadata, render queue, account/session state, usage metering, API worker jobs and private object storage. These backends are not enabled in a deployed service yet, and specialist production-planning data plus some provider/shot-worker state still use SQLite. Do not point public users at a temporary backend until the remaining persistence boundaries, scanner, worker lifecycle, CORS and end-to-end tests are complete.

## Deploy validation

After the first Pages build:

- Confirm the deployment reports a successful Vite build and serves the Hifield homepage over HTTPS.
- Open the site in a private browser window and check the browser console/network panel for missing assets and API failures.
- Verify the deployed frontend's API requests target the intended HTTPS backend origin, not `localhost`.
- Test login, project ownership boundaries and media access only after the backend and persistent storage are configured.

## Backend environment variables (backend only)

Once a trusted HTTPS FastAPI origin exists, set only this public frontend variable in Cloudflare Pages:

- `VITE_HIFIELD_API_URL=https://<your-api-host>`

Never put Supabase service-role keys, `HIFIELD_AUTH_SECRET`, `HIFIELD_WORKER_SECRET`, scanner tokens or provider API keys in Cloudflare Pages variables.

The planned backend configuration uses:

- `HIFIELD_AUTH_BACKEND=supabase`
- `HIFIELD_PLATFORM_DATA_BACKEND=supabase`
- `HIFIELD_PROJECTS_BACKEND=supabase`
- `HIFIELD_RENDER_QUEUE_BACKEND=supabase`
- `HIFIELD_MEDIA_STORAGE_BACKEND=supabase`

plus backend-only `SUPABASE_URL`, `SUPABASE_SERVICE_ROLE_KEY`, unique Hifield auth/worker secrets, Redis, scanner endpoint/token, HTTPS public origin and exact CORS origins. Do not enable these toggles until the backend secret manager contains the values and the remaining SQLite persistence boundaries are understood.

## Current status and blockers

- Cloudflare account is connected, but no Pages project or successful Pages deployment has been verified.
- Render workspace is connected, but it currently contains no Hifield service.
- Supabase project `Hifield` is active. Postgres migrations for private project data, render queue leases, durable account/session storage, usage metering and API worker jobs have been applied and smoke-tested.
- Auth, project, queue and platform-data backends remain opt-in; no deployed backend has been switched to them.
- Malware scanner is not configured. Project asset uploads correctly fail closed until it is.
- Specialist production-planning records and separate provider/shot-worker state still have SQLite dependencies.
- FFmpeg render execution still uses worker-local staging. A persistent worker lifecycle and shared-media end-to-end validation are not complete.

Cloudflare Pages can host the static frontend, but it does not host the FastAPI engine or a persistent render worker. A Pages build alone is not a complete Hifield deployment.
