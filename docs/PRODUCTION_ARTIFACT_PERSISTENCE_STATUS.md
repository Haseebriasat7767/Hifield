# Production Artifact Persistence Status

## Durable Supabase records

When `HIFIELD_PLATFORM_DATA_BACKEND=supabase` and `HIFIELD_AUTH_BACKEND=supabase`, production workflow records are stored in the service-role-only `hifield_plan_artifacts` table. Reads and updates are scoped by authenticated owner, plan, artifact type and record ID.

The durable record workflows include:

- Canonical identity references and replacement.
- Continuity, visual-quality and director reviews, including approval and stale-manifest checks.
- Semantic film review, story intelligence and screenplay-to-film verification.
- Reactive choreography.
- Dialogue takes, pending dialogue candidates, music/SFX asset records, audio-aligned animation and acting tracks.
- Audio-visual synchronization reports and approval, plus sync correction plans.
- Visual lip-sync reports and correction candidates, including approval and corrected acting-track versions.
- Visual and screenplay-directed repair task sets, submission, evaluation and human approval.
- Director-cut EDL versions and final-cut review snapshots.
- Actor animation export packages.
- Character reconstruction briefs, generation records and rigging task records.

Canonical artifact identity is composite across owner, plan, artifact type and record ID, so related records may safely reuse an ID in separate artifact types (for example, a dialogue candidate and its alignment). Canonical set replacement and dialogue-take approval use transaction-backed RPCs. Review and task state transitions use owner-scoped updates and preserve source manifests where the workflow depends on source freshness.

## Durable orchestrator queue

Per-shot generation requests and repair requests are stored in `hifield_platform_jobs` in Supabase mode. The dedicated orchestrator worker now uses separate service-role RPCs for:

- Atomic claim with `FOR UPDATE SKIP LOCKED`.
- Lease expiry recovery and bounded attempts.
- Provider job ID checkpointing and heartbeat renewal.
- Lease-token-fenced completion and failure/retry.
- Owner-scoped plan job listing and repair task checkpoints.

The generic API worker queue explicitly excludes orchestrator shot and repair jobs so two worker classes cannot race for the same task. The dedicated worker selects Supabase automatically when both the platform data and auth backends are configured for Supabase.

## Media and cutover boundaries

This phase migrates workflow records and queue state; it does not silently migrate pre-existing SQLite databases or activate production services.

- Generated character GLB outputs retain their local compatibility copy and are uploaded to the private `character-library` namespace in cloud mode. Successful uploads now return a durable object reference and short-lived signed download URL; failed uploads remain explicitly marked unavailable/upload_failed rather than being reported as stored.
- Provider lifecycle state for Replicate video jobs is now mirrored to the service-role-only `hifield_provider_tasks` table when Supabase auth and platform-data backends are enabled. A worker can rehydrate provider status metadata after its local job JSON is unavailable.
- When `HIFIELD_MEDIA_STORAGE_BACKEND=supabase`, generated shot videos and raw Kling repair segments are uploaded to the private `hifield-assets` bucket under owner/project namespaces. Responses receive short-lived signed URLs; durable bucket/object references are retained in provider records and shot/repair results.
- Merged repair outputs are also uploaded to private storage. Repair processing can retrieve bounded signed video URLs only from the configured Supabase project/bucket host; arbitrary external URLs are rejected by this retrieval path.
- Generated repair source segments and neighboring stills are copied into the same private owner/project namespace before Kling submission. Existing private project/image/character-library object references are reused only after owner and namespace validation, with fresh signed URLs; a canonical identity image that exists only on another machine's local filesystem still fails closed until migrated. Signed source URLs are short-lived and refreshed at the authenticated job-status boundary.
- Generated speech, music and SFX now upload to the private `hifield-assets` bucket under the account's `audio` namespace when media storage is in Supabase mode. Durable `supabase-object://` references are stored with the workflow asset records; API responses and audio-asset listings mint fresh short-lived signed playback URLs.
- Newly generated images also upload to the private `images` namespace and return short-lived signed URLs plus durable object references. Existing project uploads already use the private bucket and malware-scan gate. Legacy local image references are not bulk-migrated by this change.
- The renderer now resolves private object references and owner-validated signed Supabase URLs for both picture and audio inputs into bounded worker-local staging. Render submission validates that signed URLs use the configured project host, private bucket, and the requesting account's audio/render-artifact namespace. Completed renders already persist to the private render-artifacts namespace and their status responses mint fresh signed URLs.
- Actor animation export packages and character rig/reconstruction manifests are structured workflow artifacts in the durable artifact store rather than standalone local media files. Generated character GLB binaries still use the earlier best-effort Storage backup path and need stronger upload/recovery guarantees.
- The local video directory remains a compatibility/cache copy, and this migration does not automatically convert existing media URLs or SQLite media references. Signed URLs expire; API listing/status routes must mint fresh URLs before playback or later provider use. Image/reference media outside the video repair path and other generated binary families still require their own end-to-end object-reference handoff before claiming the entire platform is storage-independent.
- User-uploaded media remains fail-closed until the HTTPS malware scanner is configured and returns the required clean verdict, format validation and SHA-256 evidence.
- Existing SQLite users, plans, audio assets, cuts, repair tasks, character records and job rows are not automatically copied into Supabase. Export, reconciliation, backfill and rollback must be completed before switching an environment that contains production data.
- The Supabase worker RPCs and record repositories have been smoke-tested, but this does not mean a worker service is deployed or running.

## Deployment gate

Do not enable the all-Supabase production profile until all of the following are true:

1. Supabase auth, platform records, projects, render queue and private media storage are configured with backend-only credentials.
2. The dedicated orchestrator worker is deployed and verified against the Supabase queue.
3. The media pipeline stores and resolves every generated source/output through durable private storage across worker restarts.
4. The malware scanner is configured and independently validated.
5. SQLite data migration, reconciliation and rollback are completed for any environment with existing records.
6. Backups, quotas, monitoring, rate limits, TLS, incident response and independent security review are complete.

The preflight is a configuration-shape check only. It cannot prove the above operational controls or grant production approval.
