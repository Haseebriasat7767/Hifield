# Production security status

Last reviewed: 2026-12-24

Repository update: authenticated audit-history API and tenant-isolation regression coverage added in commit `0fdb14893333c2090afc30faaf7d9eb61d74fb69`. CI is pending for this change.

## Current protections

- API routes under `/api/v1/` require a valid bearer token except the explicitly public registration, login, plans, signed billing webhook, and worker callback endpoints.
- Project API paths are checked against the authenticated account's project owner ID by the API middleware.
- Project records created through the project API are assigned to the authenticated account. Legacy rows with a null owner are not silently reassigned.
- Render status, retry and output access are scoped to the render-job owner.
- Static media access now fails closed: render files require a matching render-job owner; project-generated JSON artifacts require a matching project owner; unindexed root-level media and unknown media namespaces return 404.
- Worker claim/complete/fail endpoints require the dedicated worker secret, use constant-time comparison, and now bind completion/failure to an unexpired per-claim lease token. Expired leases are reclaimed only for API-worker job kinds.
- Billing webhook ingress verifies an HMAC signature and persistently deduplicates provider event IDs/payload hashes; provider settlement processing is intentionally not enabled.
- Generated image API outputs are written beneath the authenticated account's private character-media namespace; image usage is attributed to that account.
- Generated speech, music and sound-effect files are also written beneath the authenticated account's character-media namespace; the speech API now passes the authenticated owner into the generator.
- Character reconstruction references must be owned local media or HTTPS URLs on explicitly configured trusted hosts; stored briefs are revalidated before provider submission.
- Reused local media in film assembly, render inputs, plan identity references, music assets and approved shot repairs is checked against the requesting account's character, video, render or project ownership record; character references are rechecked before 3D provider fetches.
- S3 upload intents are account-prefixed and short-lived, with a restricted filename/MIME contract, signed 1–50 MiB content length and an AES-256 server-side encryption request; bucket policy enforcement and content scanning remain deployment requirements.
- Uploaded S3 objects are registered to their owner, and the completion endpoint verifies signed size, MIME type, encryption metadata and a ranged-read file signature check for supported formats. MIME spoofing and unknown binary formats are rejected. New uploads remain `pending_scan` and unavailable until a real malware scanner and deeper format validation approve them. An authenticated cleanup endpoint removes only the caller's expired `pending_upload` objects (24 hours) and `rejected` objects (7 days); it preserves `pending_scan` and active/quarantined states, uses exact registry object keys, and records deletion audit events.
- Access tokens carry persisted session IDs; users can list active sessions, revoke a session, log out, or revoke all sessions. Refresh tokens are stored as hashes, rotate on use, and replay of a used token revokes the token family and its access sessions. Session, refresh-token and upload events are written to an append-only local security audit table. An authenticated, tenant-scoped, bounded audit-history API exposes only the caller's own events; it is not a centralized tamper-proof log sink.
- Login and registration have separate per-process rate limits by default; when `HIFIELD_REDIS_URL` is configured, API throttling uses an atomic shared Redis sliding window and fails closed with 503 if Redis is unavailable. Declared request bodies above 50 MB are rejected before parsing.
- Per-process request throttling and baseline browser security headers are enabled.

## Not production-complete — launch blockers

1. **Generation jobs and generated assets:** image outputs from authenticated API workflows now use account namespaces, and video jobs have owner checks; however, provider task status and queue listings are scoped to the owning account and have negative cross-account regression coverage; worker callbacks remain restricted by the separate worker secret and lease token. Provider-generated asset registration/download coverage and a complete route-by-route negative API matrix remain outstanding. S3 upload intents now have an owner-scoped registry and verification state, but malware scanning, full parser-based validation and activation are not implemented.
2. **Project artifact coverage:** the current static-media allowlist covers the eight project artifact namespaces currently written by `main.py`. Every new media namespace must be added only with an ownership check; uploaded source files and provider downloads need the same treatment. Remote reconstruction references are restricted to explicitly configured hosts, but provider-side redirect behavior and trusted-host governance still need verification.
3. **Tenant isolation outside project routes:** account-scoped predicates and cross-tenant regression tests now cover research experiment/evaluation access and billing reservation settlement/release, alongside plan, usage, job and repair-task scoping. Project visual-profile, visual-check, temporal-continuity, motion-tracking and camera-path routes inherit project-owner enforcement in API middleware and have negative cross-account route coverage; a complete route-by-route matrix and independent review remain required. Authentication alone is not authorization.
4. **Authentication lifecycle:** persisted access-session revocation and refresh-token rotation/replay defense are implemented, but MFA, verified email, secure account recovery and per-device metadata are not implemented. A tenant-scoped user-facing security audit-history endpoint is available; centralized immutable forwarding remains outstanding.
5. **Rate limiting:** a shared Redis sliding-window limiter is implemented when `HIFIELD_REDIS_URL` is configured; otherwise the API uses a process-local fallback. Production must configure and monitor Redis, enforce proxy/ASGI streaming limits because Content-Length can be absent on chunked requests, and add abuse monitoring.
6. **Storage and infrastructure:** SQLite and local disk are single-host foundations. Production needs private object storage with short-lived signed URLs, encryption/key management, backups and tested restore, TLS termination, secret management, monitoring/alerting, and a distributed queue with authenticated worker identities.
7. **Operational assurance:** basic append-only security audit events are stored locally for session, refresh-token and upload actions, but tamper-evident centralized log forwarding, security alerting, dependency/container/secret scanning, external penetration testing, incident response, retention/deletion procedures, and privacy/legal review are not evidenced as complete.

## Launch policy

Do not expose Hifield as a public multi-tenant production service until every blocker above has an implementation, automated tests (including account A versus account B denial), and operational evidence. The security posture endpoint must remain conservative; a successful unit-test suite alone is not a penetration test or deployment approval.


## Storage scanning and retention automation

The dedicated Hifield worker periodically scans pending uploads and enforces retention (default interval: 15 minutes; configurable with `HIFIELD_STORAGE_MAINTENANCE_INTERVAL`). The worker loop fails closed: when scanner configuration or service access is missing, uploads remain unavailable and are retried later.

Configure `HIFIELD_MALWARE_SCAN_URL` (HTTPS only) and `HIFIELD_MALWARE_SCAN_TOKEN`. The trusted scanner receives the private bucket/key, asset ID, MIME type and declared size. A clean result is accepted only when the scanner also returns `format_valid: true`, a parser identifier, and a 64-character SHA-256 digest. An infected result moves the asset to `quarantined`; unavailable or malformed scanner responses do not activate it. The scanner service must independently fetch the private object, enforce actual byte limits, run format-specific parsers and malware detection, and return the digest of the bytes it inspected. Deployments must restrict scanner network access and secret exposure.

Retention defaults: pending upload 24 hours; rejected 7 days; unscanned pending asset 14 days; quarantined asset 30 days. Available assets are never removed by this cleanup routine. Cleanup first atomically claims an eligible registry row as `deleting`, then deletes its exact private S3 key, and finally removes the owner-scoped registry row; failures restore the previous state for retry. Stale deletion claims are recoverable after a one-hour lease, including after worker interruption. A worker-authenticated maintenance endpoint is also available for externally scheduled operations.

## Remaining deployment / assurance work

The repository now includes the worker scheduling hook and fail-closed scanner contract, but an actual scanner service, private S3 policy, credentials, network isolation, lifecycle policy verification, and production monitoring must be configured in the deployment. The scanner integration cannot be considered operational until a real service is configured and its parser/malware behavior is independently tested. Full API endpoint penetration testing and independent security review remain required.
