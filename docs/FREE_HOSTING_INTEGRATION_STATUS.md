# Hifield free-hosting integration status

## Deployed foundation
- Frontend: Cloudflare Pages at https://hifield.pages.dev.
- API: Supabase Edge Function `hifield-api` (version 3).
- Persistence: Supabase Postgres with owner-scoped RLS policies.
- Assets: private Supabase Storage bucket `hifield-assets`.

## Implemented in the free API
- Supabase Auth bearer-token verification.
- Owner-scoped project list, create, read, update and delete.
- Project workspace autosave/load stored in the `projects.data.workspace` JSON field.
- Project continuity facts: list, create, update, delete and canonical context.
- Project asset metadata: list, create and delete.

## Frontend changes
- Supabase Auth registration, sign-in, session restore, refresh and sign-out.
- API requests attach the current Supabase access token and refresh/retry once after 401.
- Default API base points to the deployed Supabase Edge Function.
- Project list response is normalized and create response reads the project ID.

## Important limits
The Edge Function is not a replacement for Hifield's Python/FastAPI engine. Existing creative generation, image/video/audio providers, semantic vision, FFmpeg rendering, 3D/Blender, and the long-running worker routes still require the Python engine and provider credentials. Render's free service creation was blocked because the connected Render account required payment information. No paid service was created. Supabase Edge Functions cannot host a persistent FFmpeg worker or provide free GPU inference.

## Launch checks still required
- Confirm Supabase Auth email-confirmation and redirect settings for `https://hifield.pages.dev`.
- Verify sign-up/sign-in and owner isolation in a real browser session.
- Confirm Cloudflare Pages deployment rebuilt after the latest GitHub commits.
- Migrate remaining API routes and assets to cloud-safe storage.
- Provide a separately hosted worker for FFmpeg and provider callbacks.
- Run tenant-isolation, backup/restore and end-to-end acceptance tests before public launch.
