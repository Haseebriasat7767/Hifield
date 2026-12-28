# Hifield Cloudflare Free Execution Architecture

## Scope and safety

This architecture replaces Render for the parts of Hifield that fit Cloudflare Workers: authenticated API orchestration, short-lived tasks, queue-based dispatch, status callbacks, and webhooks. It does not claim that a Worker is a persistent Linux/FFmpeg host.

Preserve the existing Cloudflare Pages site, `hifield-ai` Worker, Workers AI binding, Supabase Edge Function, Postgres database, and private `hifield-assets` bucket. Do not create paid subscriptions, enable paid inference, or change `HIFIELD_VIDEO_ENABLED=false`.

## Repository and account audit (2026-12-29)

- Existing Worker source: `cloudflare/hifield-ai/worker.js`.
- Existing Worker config: `cloudflare/hifield-ai/wrangler.toml`; it preserves the AI binding and video-off variable and now declares the producer/consumer bindings for `hifield-production-jobs` and its DLQ. These are configuration declarations only; the Cloudflare Queue resources have not been created.
- Cloudflare account queue listing returned zero queues at the initial audit.
- Existing Python engine has a durable job lifecycle in `engine/app/platform_services.py` and worker implementation in `engine/app/worker.py`.
- Worker API routes include authenticated claim/complete/fail operations protected by `HIFIELD_WORKER_SECRET`.
- Existing render queue uses Supabase Postgres leases, but the FFmpeg worker still requires a Python/Linux runtime and local media paths. Existing documentation explicitly says shared media storage and a separate worker deployment are still required.

## Free Cloudflare layer

Use Cloudflare Queues as a notification/dispatch buffer for short jobs and worker wake-ups. Free tier currently includes 10,000 operations/day, up to 10,000 queues/account, and 24-hour maximum message retention. A typical delivered message costs one write, one read, and one delete operation. Keep messages small (IDs and metadata only; never media bytes).

Proposed resources:
- `hifield-production-jobs` — producer/consumer queue.
- `hifield-production-jobs-dlq` — dead-letter queue.
- Worker producer binding: `HIFIELD_JOBS`.
- Consumer: `hifield-ai`, low initial concurrency, bounded batch size, retry delay, DLQ.

The queue should carry opaque job identifiers and routing metadata only. Durable job state, ownership, lease tokens, results, and media remain in Supabase. Queue delivery is at-least-once, so consumers must be idempotent and use the existing job lease/fencing-token model.

## Execution boundary

Cloudflare Worker consumers can:
- validate and dispatch job notifications;
- run bounded JavaScript orchestration;
- call configured APIs;
- process lightweight AI/API operations within Workers runtime limits;
- update job state through authenticated backend endpoints.

They cannot host the current Python worker or provide a persistent Linux process for FFmpeg/Blender. The existing Python worker must run somewhere that supports its runtime and dependencies. Do not mark final rendering or the persistent render worker complete merely because Queues are configured.

## Single-service free-first worker deployment

The engine container now has an opt-in PID-1 supervisor at `engine/scripts/run_api_and_worker.py`.
It can start `python -m app.worker` (shot orchestration) and `python -m app.render_worker`
(FFmpeg film assembly) independently before the API, monitors every child, forwards termination,
and exits non-zero if a child exits unexpectedly. The Docker image uses this supervisor as its
entrypoint. The Render Blueprint enables only the FFmpeg render worker; the shot orchestrator
remains disabled while `HIFIELD_VIDEO_ENABLED=false`, so queued generation jobs are not consumed
and failed merely because paid/provider inference is not configured.

This is a single-instance, free-tier compromise rather than a durable always-on worker:
- Render free web services can sleep when idle; a Cloudflare Queue consumer's authenticated
  dispatch request can wake the API service, after which the embedded poller claims the durable
  Supabase job. Cold starts may exceed a single request window, so queue retries remain enabled.
- Keep exactly one service instance for this embedded topology unless a deliberate multi-worker
  capacity plan is introduced. Supabase lease tokens remain the protection against duplicate claims.
- A free service may suspend between requests, so long-running renders are not guaranteed to finish
  uninterrupted. Expired leases and retries provide recovery, not uninterrupted execution.
- The supervisor is opt-in and the Render Blueprint is only configuration; neither creates a
  Render service or configures secrets automatically.

Required runtime secrets remain dashboard-only: Supabase service-role key and the worker/dispatch
secrets. Never put them in Git, Pages variables, or the public Worker bundle. Keep paid video
inference disabled until the owner explicitly approves a provider and budget.

## Bridge implementation and activation gates

Implemented in the repository:
- `queue-producer.js` exposes an internal endpoint at `/internal/queue/wakeup`, authenticated by the Cloudflare secret `HIFIELD_QUEUE_PRODUCER_SECRET`. It validates the versioned message and sends only opaque IDs/metadata through the `HIFIELD_JOBS` binding.
- `queue-consumer.js` validates wakeups, forwards them over HTTPS to the engine dispatch endpoint, and applies bounded timeouts, idempotency keys, and retry/ack rules.
- `engine/app/platform_services.py` exposes `/api/v1/platform/workers/queue-dispatch`, authenticates the worker secret, and verifies the durable job's owner and project before accepting the notification.
- Node tests cover producer authentication, schema validation, queue publish failure, consumer retries, and malformed messages. Python tests cover dispatch authentication and tenant/project scope.

Still required before queue activation:
1. Deploy the Python engine API and compatible Python worker to a supported execution host, or validate a Cloudflare-compatible execution path for specific job types. The existing Python/FFmpeg worker is not a Workers runtime workload.
2. Extend the dispatch endpoint to deliver a real wake-up to that running worker. The current endpoint validates the persisted job and returns an idempotent acceptance; it does not execute or lease the job. Do not acknowledge live production jobs as though this were execution.
3. Configure `HIFIELD_JOB_DISPATCH_URL`, `HIFIELD_WORKER_SECRET`, and `HIFIELD_QUEUE_PRODUCER_SECRET` as runtime secrets only; never put secrets in source or frontend variables.
4. Connect job creation to the producer only after the dispatch target can process the wake-up. Preserve the existing Supabase job queue as source of truth and its polling fallback.
5. Keep service-role keys out of the Worker; prefer the existing authenticated worker-secret boundary.
6. Verify queue metrics, worker logs, job lease fencing, tenant isolation, retries/DLQ, and a complete non-paid acceptance workflow before production readiness.

## Rollout order

1. Keep current Pages and Worker deployment intact.
2. Add queue resource and binding only alongside tested producer/consumer code.
3. Deploy a new Worker version with the existing AI binding and video-off variable preserved.
4. Smoke-test with a synthetic no-op message; verify one successful ack and one controlled retry/DLQ test.
5. Connect the Python engine only after its URL and worker secret are configured.
6. Run a short, non-paid acceptance workflow. Keep paid video generation disabled.

## Current status

The repository now contains tested producer and consumer code, Wrangler binding declarations, and an authenticated owner/project-scoped dispatch validation endpoint. Queue resources have not been created, the Worker has not been redeployed with the new producer endpoint, runtime secrets are not configured, and job creation is not yet publishing wakeups. The dispatch endpoint is validation-only until a compatible execution worker is reachable. Existing Pages, Worker, Supabase services and private storage are preserved; no paid resource has been created. Queue provisioning and publishing remain gated to avoid accumulating messages that cannot trigger real work.
