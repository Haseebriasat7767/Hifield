# Hifield Cloud — Render-like PaaS roadmap

Hifield Cloud is a multi-tenant platform control plane for deploying and operating customer applications. It is a separate product surface inside Hifield, not merely a wrapper around the existing Hifield film renderer.

## Product scope

- Git-connected static sites, web services, private services, background workers and cron jobs.
- Per-service build/start settings, environment configuration, deployments, rollbacks and release history.
- Runtime logs, build logs, health checks, resource metrics, domains and TLS.
- Workspace ownership, role-based access, usage metering, quotas and audit events.
- Provider adapters so the control plane can target Cloudflare-native runtimes first and container infrastructure later.

## Architecture

1. **Control plane:** React dashboard; authenticated API; tenant-scoped service/deployment/domain metadata in Supabase Postgres.
2. **Build plane:** isolated build jobs, source checkout, dependency install, artifact generation and immutable artifact references. Build execution must not run untrusted customer code inside the API process.
3. **Runtime plane:**
   - Static sites: Cloudflare Workers Static Assets / Pages-compatible deployment.
   - JavaScript/TypeScript edge services: Workers for Platforms dispatch namespaces.
   - Container services: a separately provisioned container runtime adapter. Cloudflare Containers APIs are an option to evaluate; availability, account eligibility and pricing must be verified before activation.
4. **Operations plane:** deployment event stream, structured logs, health probes, metrics, alerts, quotas and cleanup.
5. **Secrets:** service environment values are stored only as AES-256-GCM authenticated ciphertext. Set `HIFIELD_CLOUD_ENCRYPTION_KEY` as a URL-safe base64 encoding of exactly 32 random bytes in the backend secret store. The key is never placed in the browser, database plaintext, or Git. The API fails closed if it is absent or invalid.

## Free-first constraints

- Existing Hifield Studio site on Cloudflare Pages is the only currently verified live service.
- Supabase holds the control-plane schema; no service creation/deployment API is connected yet.
- New service drafts in the dashboard are saved to that browser only and are not deployments.
- The Render free service attempt previously required payment details. Do not create Render services or other billable infrastructure without explicit user approval.
- Cloudflare Workers for Platforms, Containers, builds, R2, and custom domains have product-specific availability and/or usage limits. Do not assume all capabilities are included in a free plan.
- Long-running Docker/FFmpeg workloads cannot be promised on an edge Worker runtime. Keep film rendering as a separate container workload.

## Delivery phases

### Phase 1 — Control-plane foundation
- [x] Add Hifield Cloud dashboard and navigation.
- [x] Add tenant-owned service, deployment, environment, domain and log tables.
- [x] Enable RLS and revoke direct client-role grants; backend-only access.
- [x] Add foreign-key indexes.
- [x] Add authenticated service CRUD/read API and server-side owner checks.
- [x] Deploy `hifield-cloud-api` as a Supabase Edge Function with gateway JWT verification enabled.
- [x] Connect the Hifield Cloud dashboard to the Edge Function for service listing/creation and queued deployment requests.
- [x] Add deployment request/history and log-read API (requests remain queued; no build runner is connected).
- [x] Add AES-256-GCM encrypted environment-variable write path and metadata-only listing; key configuration is required and the endpoint fails closed without it.
- [x] Add append-only control-plane audit-event storage and API audit writes.
- [ ] Configure `HIFIELD_CLOUD_ENCRYPTION_KEY` in Supabase Edge Function secrets; until then, environment-variable writes intentionally fail closed.
- [ ] Verify the dashboard build and Cloudflare Pages release, then perform an authenticated live API smoke test.

### Phase 2 — Git and build system
- [ ] GitHub App/OAuth installation and webhook signature verification.
- [ ] Build queue, idempotent build lifecycle and cancellation.
- [ ] Isolated build runner with resource/time limits and artifact storage.
- [ ] Build log streaming and immutable release artifacts.

### Phase 3 — Runtime adapters
- [ ] Cloudflare static asset deployment adapter.
- [ ] Workers for Platforms script deployment adapter.
- [ ] Container runtime adapter behind a strict capability/cost gate.
- [ ] Health checks, routing, rollback and crash recovery.

### Phase 4 — Operations
- [ ] Runtime/build logs, metrics and service events.
- [ ] Domains, DNS verification and TLS.
- [ ] Usage metering, quotas, abuse controls and retention.
- [ ] Cross-tenant isolation, security tests and incident audit.

### Phase 5 — Public SaaS readiness
- [ ] Workspace/team membership and roles.
- [ ] Customer onboarding, docs, API tokens and CLI.
- [ ] Billing only after an explicit product/pricing decision.
- [ ] Load, penetration and disaster-recovery tests.

## Current release boundary

The schema, dashboard and authenticated API are in the repository. The `hifield-cloud-api` Supabase Edge Function is deployed with JWT verification enabled. It validates the Supabase Auth identity, applies owner filters, creates and manages service metadata, records deployment requests, reads logs/deployment history and stores AES-256-GCM-encrypted environment values when the encryption key is configured. The dashboard now calls this API for service listing/creation and deployment requests. Environment-variable writes remain disabled until `HIFIELD_CLOUD_ENCRYPTION_KEY` is added to function secrets. Deployment requests remain queued because GitHub ingestion, an isolated build runner and runtime adapters are not connected; the frontend Pages release and authenticated live smoke test still need verification. The next implementation unit is dashboard/API integration, then signed Git source ingestion and an isolated build runner.
