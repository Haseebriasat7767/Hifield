# Production security status

Last reviewed: 2026-12-24

## Current protections

- API routes under `/api/v1/` require a valid bearer token except the explicitly public registration, login, plans, signed billing webhook, and worker callback endpoints.
- Project API paths are checked against the authenticated account's project owner ID by the API middleware.
- Project records created through the project API are assigned to the authenticated account. Legacy rows with a null owner are not silently reassigned.
- Render status, retry and output access are scoped to the render-job owner.
- Static media access now fails closed: render files require a matching render-job owner; project-generated JSON artifacts require a matching project owner; unindexed root-level media and unknown media namespaces return 404.
- Worker claim/complete/fail endpoints require the dedicated worker secret, use constant-time comparison, and now bind completion/failure to an unexpired per-claim lease token. Expired leases are reclaimed only for API-worker job kinds.
- Billing webhook ingress verifies an HMAC signature and persistently deduplicates provider event IDs/payload hashes; provider settlement processing is intentionally not enabled.
- Per-process request throttling and baseline browser security headers are enabled.

## Not production-complete — launch blockers

1. **Generation jobs and generated assets:** video job IDs and provider status polling are not yet backed by a durable account-owned job registry. Image generation writes files into the unscoped media root. Root media is now denied, but those workflows need migration to owner-scoped assets before they can be safely re-enabled for customers.
2. **Project artifact coverage:** the current static-media allowlist covers the eight project artifact namespaces currently written by `main.py`. Every new media namespace must be added only with an ownership check; uploaded source files and provider downloads need the same treatment.
3. **Tenant isolation outside project routes:** platform plans, research records, billing, usage, orchestration plans, worker jobs, repair tasks and visual/analysis records need a table-by-table ownership audit and negative cross-account API tests. Authentication alone is not authorization.
4. **Authentication lifecycle:** access tokens are signed and expire after 24 hours, but there is no complete refresh/revocation/session-device system, MFA, verified email, or secure account recovery flow.
5. **Rate limiting:** the current limiter is process-local. Production needs shared Redis or API-gateway limits, separate login/register limits, request/body size limits, and abuse monitoring.
6. **Storage and infrastructure:** SQLite and local disk are single-host foundations. Production needs private object storage with short-lived signed URLs, encryption/key management, backups and tested restore, TLS termination, secret management, monitoring/alerting, and a distributed queue with authenticated worker identities.
7. **Operational assurance:** dependency and container scanning, secret scanning, audit logs, external penetration testing, incident response, retention/deletion procedures, and privacy/legal review are not evidenced as complete.

## Launch policy

Do not expose Hifield as a public multi-tenant production service until every blocker above has an implementation, automated tests (including account A versus account B denial), and operational evidence. The security posture endpoint must remain conservative; a successful unit-test suite alone is not a penetration test or deployment approval.
