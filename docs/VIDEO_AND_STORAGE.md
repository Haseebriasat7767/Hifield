# Video generation and permanent media storage

## Permanent project media

Hifield stores project media in the private Supabase Storage bucket `hifield-assets`.

- Object paths are scoped as `<auth-user-id>/<project-id>/<asset-id>/<filename>`.
- Storage RLS checks both the authenticated user folder and ownership of the project row.
- Project asset metadata is stored in `public.project_assets`; it contains the private object path, not a public URL.
- The API creates one-hour signed URLs when listing project assets. Signed URLs expire and are refreshed when the library is reloaded.
- Browser uploads go directly to Supabase Storage, then register metadata through the authenticated Hifield API.
- Generated images and voice files are uploaded to the same private bucket when a project is selected.
- Current object limit: 50 MiB. Allowed MIME types are MP4/WebM, JPEG/PNG/WebP, supported audio formats and JSON.
- The bucket is private. Do not change it to public.

The current implementation validates MIME type and account/project path ownership. A dedicated malware scanner is not configured, so do not describe uploads as malware-scanned or use this for untrusted public uploads yet.

## Video generation adapter

The Cloudflare Worker `hifield-ai` includes:
- Text-to-video: `alibaba/happywan`
- Image-to-video: `alibaba/hh1.1-i2v`
- Output download, private Supabase Storage upload and project asset registration.

The route is `POST /v1/media/videos`. It requires an authenticated Supabase session, `project_id`, and `confirm_provider_costs: true`.

**The route is intentionally disabled by default.** Set the Worker variable `HIFIELD_VIDEO_ENABLED=true` only after reviewing provider costs and configuring an approved payment or BYOK arrangement. The frontend requires a separate user consent checkbox too.

Cloudflare documents third-party model calls as Unified Billing or BYOK. Unified Billing requires purchased credits; BYOK uses the user's own provider credentials and may still be chargeable by that provider. The current 720P configuration is listed at $0.14 per second for text-to-video and $0.14 per second for image-to-video. That is approximately $0.70 for a five-second clip or $2.10 for fifteen seconds, before any changes in provider pricing. The free hosting plan does not make third-party video inference free. Do not enable video generation for this account without explicit approval.

## Reproducible Worker configuration

See `wrangler.toml` for the AI binding and safe disabled default. Deployments must preserve the `AI` binding. Never commit provider secrets, Supabase service-role keys or user access tokens.
