# Production Artifact Persistence Status

## Cloud-backed when `HIFIELD_PLATFORM_DATA_BACKEND=supabase`

The following plan-scoped artifacts use `hifield_plan_artifacts` with owner, plan, type, payload, status, and timestamps:

- Canonical identity references (replacement and listing).
- Continuity review (create, read, approval).
- Visual quality review (create, read, approval).
- Director review (create, read, approval).
- Semantic film review (create and read).
- Story intelligence (create and read).
- Script-to-film verification (create and read).
- Reactive choreography (create and read).

Review approval updates are owner-, plan-, type-, and artifact-ID-scoped. Release readiness and release-manifest checks read the durable review artifacts in Supabase mode. The service-role-only table has RLS enabled and no client-role access.

## Still SQLite-backed or not yet durably persisted

These workflows must not be considered cloud-complete:

- Dialogue candidate assets, audio/music/SFX assets, dialogue animation and acting.
- Audio-visual sync reports and sync correction plans.
- Visual lip-sync reports and corrections.
- Repair task sets and per-task submit/evaluate/approve lifecycle.
- Director-cut versions and final-cut review snapshots.
- Actor animation export packages.
- Character reconstruction briefs, generation tasks and rigging tasks.
- Orchestrator per-shot provider jobs and their worker lifecycle.

The Supabase-mode release-readiness response currently reports audio asset counts as zero because the audio-asset store has not yet been migrated. This is intentionally conservative and must not be interpreted as proof that no audio assets exist in a legacy SQLite database.

## Deployment gate

Do not enable the all-Supabase production profile or claim staging readiness until the remaining workflows above have owner-scoped cloud repositories, atomic lifecycle updates where applicable, migrations, tenant-isolation tests, and live smoke tests. A SQLite-to-Supabase data migration plan is also required before switching any environment containing existing users or production records.
