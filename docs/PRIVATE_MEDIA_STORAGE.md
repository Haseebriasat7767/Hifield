# Private shared media storage

Hifield now has an opt-in private Supabase Storage path for completed render outputs and project-owned render inputs.

## Configuration

Keep the existing local mode unless the backend is deliberately configured:

```dotenv
HIFIELD_MEDIA_STORAGE_BACKEND=local
HIFIELD_SUPABASE_STORAGE_BUCKET=hifield-assets
SUPABASE_URL=https://YOUR_PROJECT_REF.supabase.co
SUPABASE_SERVICE_ROLE_KEY= # backend secret only
```

When set to `supabase`, successful render outputs are uploaded under
`<owner-id>/render-artifacts/renders/<job-id>.mp4` in the private bucket.
The render job stores an internal object reference, not a public URL. An
authenticated owner-scoped job lookup creates a 5-minute signed URL. A
different account cannot resolve that reference. The service-role credential
must never be put in frontend configuration or chat.

## Project asset uploads

Authenticated clients can upload a project asset through
`POST /api/v1/projects/{project_id}/assets/upload` using multipart form fields
`file`, `asset_type`, and optional `name`. The endpoint streams the upload to a
temporary file, enforces a 2 GB ceiling and MIME allowlist, uploads to the
owner/project namespace, then registers the private object reference in the
project asset catalog. If catalog registration fails, it attempts to delete
the uploaded object. The endpoint requires the backend-only Supabase service
role key, `python-multipart`, and a configured HTTPS malware scanner
(`HIFIELD_MALWARE_SCAN_URL` plus `HIFIELD_MALWARE_SCAN_TOKEN`). It checks file
signatures, sends a five-minute signed download URL to the scanner, and only
registers an asset when the scanner returns `verdict=clean`, `format_valid=true`,
a parser name, and a valid SHA-256 digest. If the scanner is absent, unavailable,
or returns incomplete evidence, the upload is rejected and its object is deleted.

## Current boundary — not production-ready for full films yet

- Render input EDL entries can use `supabase-object://<owner>/<project>/<path>`.
  The API verifies that the object belongs to the authenticated owner and an
  owned project before queueing; the worker downloads it through a five-minute
  signed URL into bounded local staging before invoking FFmpeg.
- Files above 6 MB use Supabase's TUS resumable endpoint in 6 MiB chunks.
  Uploads and downloads stream in bounded chunks rather than loading entire
  videos into memory.
- Render execution and temporary FFmpeg files remain local. This does not make
  the worker horizontally scalable or suitable for ephemeral multi-instance
  hosting. Keep render queue and media worker on one persistent host until a
  dedicated worker service and durable staging lifecycle are deployed.
- Local storage remains the default. Do not switch the deployed service to `supabase` until the end-to-end
  storage integration is exercised against a staging service and the worker is
  deployed with persistent shared queue configuration.

## Verification

Unit tests cover opt-in backend selection, canonical owner-scoped object keys,
private reference ownership checks, short-lived signed URL creation, and
resumable-upload dispatch for files above the 6 MB threshold, and rejection
of cross-account render inputs.
