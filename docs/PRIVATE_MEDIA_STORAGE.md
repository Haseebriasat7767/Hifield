# Private shared media storage

Hifield now has an opt-in private Supabase Storage path for completed render outputs.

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

## Current boundary — not production-ready for full films yet

- FFmpeg still reads input clips from the engine's local `/media/` directory.
  Shared remote input resolution and upload workflows are not wired yet.
- The current Python standard-upload adapter intentionally rejects files above
  6 MB. Supabase recommends resumable/TUS uploads for larger files; a resumable
  adapter must be implemented before normal video outputs can use this mode.
- Render execution and temporary FFmpeg files remain local. This does not make
  the worker horizontally scalable or suitable for ephemeral multi-instance
  hosting.
- Local storage remains the default. Do not switch the deployed service to
  `supabase` until resumable upload, remote input resolution, and end-to-end
  owner-isolation tests are complete.

## Verification

Unit tests cover opt-in backend selection, canonical owner-scoped object keys,
private reference ownership checks, short-lived signed URL creation, and
fail-closed behavior for files above the standard-upload threshold.
