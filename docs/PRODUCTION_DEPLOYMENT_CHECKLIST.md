# Hifield production deployment checklist

This checklist is an operational gate, not a declaration that production deployment is complete.

## Secrets and identity

- [ ] Set `HIFIELD_AUTH_SECRET` to a unique cryptographically random value of at least 32 characters.
- [ ] Set `HIFIELD_WORKER_SECRET` to a separate unique cryptographically random value; never reuse the auth secret.
- [ ] Store secrets in a managed secret store; never commit `.env` files or print secrets in logs.
- [ ] Configure `HIFIELD_CHARACTER_REFERENCE_HOSTS` as a comma-separated exact-host allowlist for trusted HTTPS image hosts.
- [ ] Configure `HIFIELD_PUBLIC_BASE_URL` to the canonical HTTPS origin when providers need to fetch private account media.
- [ ] Restrict CORS to exact production frontend origins; do not use wildcard origins with credentials.
- [ ] Rotate credentials and document emergency revocation procedures.

## Network and request handling

- [ ] Terminate TLS at a trusted reverse proxy and enable HSTS only after HTTPS is enforced end-to-end.
- [ ] Enforce request-body limits at the proxy, including chunked/streamed requests; the application currently checks declared Content-Length up to 50 MB.
- [ ] Configure `HIFIELD_REDIS_URL` for the implemented shared Redis sliding-window limiter; secure Redis with TLS/authentication/private networking and alert on availability. API throttling fails closed when Redis is configured but unavailable.
- [ ] Add API-gateway limits for volumetric abuse and provider-specific budgets for login, registration, media generation, provider polling and expensive workflows.
- [ ] Restrict worker endpoints to private network ingress where possible, in addition to the worker secret.
- [ ] Configure outbound egress restrictions; only required provider APIs and approved asset hosts should be reachable.
- [ ] Verify provider-side URL fetch and redirect behavior for every configured reference host.

## Storage, queue and data

- [ ] Move from local SQLite/local media to managed database and private object storage before multi-instance deployment.
- [ ] Use per-object ownership metadata, encryption at rest, short-lived signed downloads and lifecycle retention.
- [ ] Keep object storage private; the upload-intent endpoint issues 10-minute account-prefixed PUT URLs with a signed 1–50 MiB size, allowlisted MIME type, restricted filename and AES-256 server-side encryption request.
- [ ] Enforce bucket policy to require private access and encryption; verify the deployed bucket policy matches the upload contract.
- [ ] Integrate malware scanning and file-signature validation for `pending_scan` assets; only transition assets to usable state after a clean scan, and quarantine/delete rejected objects.
- [ ] Enable malware/content scanning and actual file-signature validation for user uploads before processing or provider submission.
- [ ] Deploy a durable distributed queue with authenticated worker identities, leases and retry/dead-letter handling.
- [ ] Configure automated encrypted backups and perform a documented restore drill.
- [ ] Define account export, deletion, retention and legal/privacy workflows.

## Authentication and assurance

- [x] Implement persisted access-session revocation, active-session listing and revoke-all controls in the API.
- [x] Implement hashed refresh-token rotation with replay detection and refresh-family revocation.
- [ ] Add MFA, verified email, secure account recovery and per-device metadata.
- [x] Expose tenant-scoped user-facing security audit history; centralized immutable forwarding and alerting remain separate requirements.
- [ ] Implement verified email, MFA and secure account recovery before broad public access.
- [ ] Complete endpoint-by-endpoint tenant authorization review and automated account-A/account-B denial tests.
- [ ] Forward append-only local security audit events to a centralized immutable/tamper-evident log sink; add security alerting, incident response and on-call ownership.
- [ ] Run dependency, secret, container and infrastructure scanning.
- [ ] Obtain an independent penetration test and remediate all high/critical findings.

## Release decision

- [ ] Confirm all CI workflows pass on the exact release commit.
- [ ] Confirm production posture endpoint blockers are resolved with evidence.
- [ ] Confirm staging load, failure-recovery and backup-restore exercises pass.
- [ ] Approve launch through a named security/release owner.

**Current state:** pre-production. Public multi-tenant launch remains disabled until every applicable item is evidenced complete.
