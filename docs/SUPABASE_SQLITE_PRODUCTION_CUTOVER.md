# SQLite to Supabase production data cutover runbook

This is an operator-controlled procedure, not an automatic migration. Do not switch an environment with existing users or production records until each verification below is recorded.

## 1. Freeze and back up

1. Put the application into maintenance/read-only mode and stop all API, render and orchestrator workers.
2. Take a consistent SQLite backup of `engine/generated/platform.sqlite3` and record its SHA-256.
3. Inventory media files referenced by plans, audio assets, character records and job results. Back up the media directory separately.
4. Record row counts for every source table and the backup timestamp. Keep the original database and media backup unchanged for rollback.

## 2. Reconcile account identity first

- Every source `user_id` must already map to exactly one `hifield_users.id` in the target project.
- Do not map accounts by email alone and do not merge two IDs because their email strings match.
- Confirm that password hashes and active session/refresh-token policy are migrated by the auth migration procedure. This runbook does not migrate authentication secrets or token families.
- Stop if any owner ID is missing or ambiguous.

## 3. Map production records

Copy each source record into `hifield_plan_artifacts` using its original ID, owner, plan, type, payload, status and timestamps. Use the composite key `(user_id, plan_id, artifact_type, id)`.

| SQLite source | Artifact type |
|---|---|
| `plan_identity_refs` | `identity_reference` |
| `plan_continuity_reviews` | `continuity_review` |
| `plan_quality_reviews` | `quality_review` |
| `plan_director_reviews` | `director_review` |
| `plan_semantic_reviews` | `semantic_review` |
| `plan_story_intelligence` | `story_intelligence` |
| `plan_script_verifications` | `script_verification` |
| `plan_reactive_choreography` | `reactive_choreography` |
| `plan_audio_assets` | `audio_asset` (include original `kind` in payload) |
| `plan_dialogue_animations` | `dialogue_animation` |
| `plan_dialogue_acting` | `dialogue_acting` |
| `plan_audio_visual_sync` | `audio_visual_sync` (wrap report, source manifest and approval note) |
| `plan_visual_lip_sync_reports` | `visual_lip_sync_report` |
| `plan_visual_lip_sync_corrections` | `visual_lip_sync_correction` |
| `plan_repair_tasks` | `repair_task` |
| `plan_director_cuts` | `director_cut_version` |
| `plan_final_cut_reviews` | `final_cut_review` |
| `plan_actor_animation_exports` | `actor_animation_export` |
| `character_reconstruction_briefs` | `character_reconstruction_brief` |
| `character_reconstruction_generations` | `character_reconstruction_generation` |
| `character_rig_generations` | `character_rig_generation` |

For character records, use the reserved plan scope `__character_reconstruction__`. Preserve provider task IDs and status in each payload. Do not migrate signed URLs as permanent media references.

## 4. Migrate queues and metering

- Copy `jobs` to `hifield_platform_jobs` without changing IDs or owners.
- Clear all lease tokens and lease expiries. Convert stale `running` jobs to `queued` only after confirming that no provider submission is still active; otherwise reconcile the provider task before requeueing.
- Preserve `attempts`, result, error and timestamps. Do not reset retry counters.
- Copy `usage` to `hifield_platform_usage`, preserving event IDs and metadata.

## 5. Media reconciliation

- Copy source media into the private `hifield-assets` bucket using owner/project namespacing.
- Verify object size and SHA-256 after upload; keep bucket privacy enabled.
- Replace references only after object verification and ensure the scanner's clean verdict and asset registry entry are present where required.
- Keep local media references available until all dependent plans, EDLs, repair tasks and character exports pass end-to-end playback/render checks.

## 6. Verify before switching

For every table/type, compare source counts with target counts and reconcile every missing or duplicate ID. Verify owner and plan scoping with at least two test accounts. Re-run source-manifest checks, release-readiness checks, repair approval checks and worker claim/checkpoint/complete tests. Run the private media read/render smoke test from a fresh worker process.

Record the reconciliation report, operator, timestamp, source backup hash and target project ID. Only then set `HIFIELD_SQLITE_MIGRATION_VERIFIED=true`.

## 7. Rollback

Before accepting cloud-only writes, rollback means stopping workers, restoring the environment's SQLite backend flags and restoring the verified SQLite/media backup. After cloud-only writes begin, a rollback requires a reverse export and reconciliation; simply switching the backend flag would lose those writes. Keep the Supabase project intact until the rollback window closes.


## 8. Backfill utility (dry-run first)

The repository includes `engine/scripts/migrate_sqlite_platform_data.py`. It performs an
idempotent, batched upsert of the mapped production-plan artifacts and optionally
the platform usage and job tables. It is deliberately separate from the media
transfer step: it does not upload local media, rewrite media references, migrate
authentication credentials/session families, delete source rows, or change
backend settings.

From the repository root:

```bash
cd engine
python scripts/migrate_sqlite_platform_data.py --sqlite generated/platform.sqlite3
```

Review the JSON inventory and source SHA-256. The default invocation is read-only.
Only after the application is in maintenance mode, workers are stopped, a verified
backup exists, and every source owner ID is reconciled with `hifield_users`, run:

```bash
python scripts/migrate_sqlite_platform_data.py --sqlite generated/platform.sqlite3 --apply
```

To include usage metering and queued/terminal jobs, explicitly add
`--include-usage --include-jobs`. Queue migration aborts if it encounters a
`running` job; reconcile the provider task and stop workers before retrying.
The script clears lease tokens on imported jobs, preserves retry counts and
timestamps, and is safe to rerun because records are upserted by their durable
primary keys. Use `--batch-size` to bound request sizes.

The script does not set `HIFIELD_SQLITE_MIGRATION_VERIFIED`. That attestation
must remain unset until media transfer, per-object SHA-256/size verification,
reference reconciliation, cross-account checks, and fresh-worker playback/render
tests have all passed and the reconciliation report is recorded.


## 9. Legacy media inventory and verified transfer

The repository includes `engine/scripts/migrate_legacy_media.py`. Run from the
`engine` directory against the same frozen database and backed-up media tree:

```bash
python scripts/migrate_legacy_media.py \
  --sqlite generated/platform.sqlite3 \
  --media-root generated \
  --report generated/legacy-media-inventory.json
```

The default is a read-only inventory. It scans SQLite rows that carry a
`user_id` or `owner_id`, extracts `/media/...` references from text and JSON
columns, resolves paths under the media root, checks character-directory owner
segments, and records file size, MIME type, SHA-256 and a deterministic
owner-scoped object key. Missing files, traversal attempts and owner mismatches
are reported instead of uploaded.

After account IDs have been reconciled and the storage service credential is
configured only in the backend environment, the same command with `--apply`
uploads each eligible file to the private bucket and downloads it back through
a short-lived signed URL to verify exact byte size and SHA-256:

```bash
python scripts/migrate_legacy_media.py \
  --sqlite generated/platform.sqlite3 \
  --media-root generated \
  --report generated/legacy-media-transfer.json \
  --apply
```

Object keys are content-addressed under `{owner}/{namespace}/legacy/sha256/`;
reruns therefore target the same key. The tool does not rewrite any database
reference, does not delete local media, and does not claim that a media cutover
has occurred. Review every non-success status and separately verify all
non-`/media/` references (including historical provider URLs and existing
Storage keys) before planning an approved reference migration. The report may
contain local paths and account identifiers; keep it private and do not commit
it to the repository.
