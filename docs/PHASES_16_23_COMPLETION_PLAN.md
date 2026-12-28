# Hifield phases 16–23: completion and release programme

Last updated: 2026-12-24

This document is the execution record and acceptance contract for the remaining programme. Repository changes can be completed and tested in CI; cloud deployment, external credentials, independent assurance and model training require infrastructure, account access, data rights and human approval. No phase is declared production-complete solely because code or unit tests exist.

## Phase 16 — Production security deployment

### Implemented in the repository
- Tenant ownership checks and negative cross-account regression tests for provider tasks, Meshy tasks, visual/analysis routes and storage cleanup.
- Fail-closed malware scanner adapter. An asset remains unavailable unless the scanner returns a clean verdict, parser validation and SHA-256 evidence.
- S3 upload registration, MIME/size/signature checks, quarantine state and owner-scoped retention cleanup.
- Worker-driven scan/retention maintenance and stale cleanup lease recovery.
- Production deployment and security checklists.
- New production preflight utility checks independent auth/worker secrets, S3 bucket/region, HTTPS scanner, Redis, public HTTPS origin and explicit HTTPS CORS origins. It never prints secrets and deliberately never reports launch approval.

### Tests added
- Preflight checks cover complete configuration shape, missing/HTTP scanner, reused secrets, wildcard/local CORS and insecure Redis URL.

### External acceptance still required
- Deploy the scanner, provision managed secrets and workload IAM.
- Verify actual private S3 policy, encryption, lifecycle and scanner object access.
- Execute staging scanner tests for clean, infected, malformed, oversized, timeout and outage cases.
- Deploy Redis with TLS/private networking; configure TLS ingress, egress controls, secrets manager and immutable security logs.
- MFA, verified email, account recovery and full endpoint-by-endpoint authorization audit remain required.
- Independent penetration test and remediation.

Run from the engine directory:
    python -m app.production_preflight
    python -m app.production_preflight --json

A zero exit code means only that required configuration values have acceptable shapes. It does not connect to services or establish that they work.

## Phase 17 — End-to-end film pipeline

### Implemented foundations
- Story, screenplay, character, world, scene and shot planning workspaces.
- Image, video and speech provider adapters.
- Film Editor EDL, FFmpeg render engine and queue foundations.
- Continuity, visual quality, director, audio-visual sync and script-to-film review modules.
- Release readiness evaluator that binds mandatory human approvals to the current source manifest.

### Acceptance still required
- Run one real production through brief → screenplay → scenes → shots → generation → edit → audio → render → final export.
- Verify source asset ownership, retries, provider callback behavior and recovery after process restart.
- Validate final outputs with ffprobe and human review on supported browser/device combinations.
- Run multi-scene and long-form project tests with real provider credentials and actual media.

## Phase 18 — Provider reliability and metering

### Implemented foundations
- Provider gateway, routing/fallback metadata, usage/credit records, reservations and webhook signature/deduplication foundations.

### Acceptance still required
- Validate each provider's current API schema, credentials, rate limits, timeouts and output URLs.
- Reconcile usage and cost records against provider invoices.
- Test idempotent callbacks, duplicate events, retries, provider outages and credit settlement/refund under concurrency.
- Confirm provider-specific asset downloads are owner-scoped and object storage is durable.

## Phase 19 — Advanced editing and finishing

### Implemented foundations
- Timeline/EDL editing, clip transitions, subtitles, per-shot grade controls, voice/dialogue tracks, music/effects roles, loudness normalization and ducking foundations.
- Audio-visual sync and lip-sync review/correction plans.

### Acceptance still required
- Validate transitions, source audio, dialogue sync, music/effects mix, loudness and true-peak behavior on real exports.
- Validate frame-rate conversion, aspect ratios, long renders, cancellation, retries and partial-failure cleanup.
- Human review against reference monitors/headphones; no current claim of certified broadcast mastering or calibrated color pipeline.

## Phase 20 — Commercial platform

### Implemented foundations
- User accounts, plan catalogue, usage metering, credit reservations, signed webhook ingress and research/commercial foundations.

### Acceptance still required
- Connect a real payment processor and configure production webhook secrets.
- Validate subscription lifecycle, invoice reconciliation, tax/refund rules, failed payment recovery, chargebacks and idempotent credit settlement.
- Complete verified email, MFA, recovery, account export/deletion and privacy/legal review.
- Do not enable real billing until provider settlement and refund flows are tested in sandbox and production canary.

## Phase 21 — Scalability and infrastructure

### Implemented foundations
- SQLite-backed project, job, render and usage persistence; Redis-backed shared rate limiting when configured; worker claim/lease foundations.

### Acceptance still required
- Migrate production records to managed database with backups and point-in-time recovery.
- Deploy durable distributed queue and independently scaled workers with authenticated identities, leases and dead-letter/replay operations.
- Move media to private object storage and CDN/signed delivery with ownership enforcement.
- Load-test concurrent generation, queue saturation, database failover and storage outage.
- Add metrics, tracing, alerting, on-call runbooks and tested disaster recovery.

## Phase 22 — Production acceptance and release

### Required release evidence
- All CI workflows pass on the exact release commit.
- Staging end-to-end test report, load report, restore-drill evidence and scanner/S3 acceptance results.
- Independent security assessment with no unresolved critical/high findings.
- Dependency, secret, container and infrastructure scans.
- Named release owner signs off all launch blockers and incident-response readiness.
- Security posture remains pre-production and public launch disabled until the application's actual release gates and external evidence are complete.

## Phase 23 — Proprietary AI research

### Implemented foundations
- Research experiment registry and model research roadmap.

### Acceptance still required
- Rights-cleared data, consent/provenance and deletion controls.
- Versioned benchmark datasets and held-out evaluation.
- Baselines against current external providers and suitable open-weight models.
- Reproducible training/evaluation infrastructure and GPU budget.
- Train task-specific adapters only where measured benefit justifies it.
- Safety, privacy, memorization, copyright and robustness evaluations.
- No proprietary foundation model training is claimed.

## Overall state

- Repository foundations: substantial and covered by unit/CI checks.
- External integrations: operational only after deployment secrets and services are supplied.
- Production launch: not approved.
- Proprietary model training: not started.

The final release decision must be based on deployment evidence, not this checklist alone.

## 2026-12-29 implementation hardening

- Video inference now requires the explicit `HIFIELD_VIDEO_ENABLED=true` opt-in in addition to a provider key and model. The default is disabled, so storing credentials alone cannot trigger paid video calls.
- Provider readiness now checks both model routing and required credentials; video readiness also checks explicit opt-in. Missing requirements are returned as structured metadata instead of reporting a model name as a working provider.
- Model fallback configuration supports task-specific `HIFIELD_<TASK>_MODEL_FALLBACKS` with the existing global fallback as a compatibility default.
- Regression tests cover the spend guard, missing provider credentials, task-specific fallback precedence and accurate readiness reporting.
- These changes harden provider reliability and cost safety, but do not satisfy external provider API, invoice reconciliation, or real-footage acceptance requirements.
