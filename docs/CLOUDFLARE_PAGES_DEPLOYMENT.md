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

The current application still depends on a separately hosted FastAPI engine for server-side generation, authenticated APIs and media. The repository currently uses SQLite and local generated-media directories; those are not durable shared services on typical free web-hosting instances. Do not point public users at a temporary backend until persistence, object storage, queue execution, CORS and authentication have been migrated and tested.

## Deploy validation

After the first Pages build:

- Confirm the deployment reports a successful Vite build and serves the Hifield homepage over HTTPS.
- Open the site in a private browser window and check the browser console/network panel for missing assets and API failures.
- Verify the deployed frontend's API requests target the intended HTTPS backend origin, not `localhost`.
- Test login, project ownership boundaries and media access only after the backend and persistent storage are configured.

## Current status and blockers

- Cloudflare Pages is the selected frontend hosting target; connecting the account does not itself prove that a Pages project or deployment exists.
- FastAPI backend hosting is still to be selected/configured (Render is the proposed free-tier candidate).
- A persistent PostgreSQL database and object storage are still required; Supabase is the proposed candidate.
- SQLite/local media, background render jobs, provider API billing, malware scanning and operational safeguards need a deployment-specific migration and validation before launch.

Cloudflare Pages frontend deployment is a first hosting step, not a complete Hifield deployment.
