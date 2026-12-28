# Hifield Cloudflare Free Execution Architecture

## Scope and safety

This architecture replaces Render for the parts of Hifield that fit Cloudflare Workers: authenticated API orchestration, short-lived tasks, queue-based dispatch, status callbacks, and webhooks. It does not claim that a Worker is a persistent Linux/FFmpeg host.

Preserve the existing Cloudflare Pages site, `hifield-ai` Worker, Workers AI binding, Supabase Edge Function, Postgres database, and private `hifield-assets` bucket. Do not create paid subscriptions, enable paid inference, or change `HIFIELD_VIDEO_ENABLED=false`.

## Repository and account audit (2026-12-29)

- Existing Worker source: `cloudflare/hifield-ai/worker.js`.
- Existing Worker config: `cloudflare/hifield-ai/wrangler.toml`; it declares only the AI binding and the video-off variable.
- Deployed Worker diagram confirms the current Worker architecture; no Queue binding was discovered.
- Cloudflare account queue listing returned zero queues.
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

## Required secure bridge before queue activation

1. Deploy the Python engine API and worker to a supported execution host, or implement a separately validated Cloudflare-compatible execution path for the specific job types.
2. Configure `HIFIELD_ENGINE_URL` and `HIFIELD_WORKER_SECRET` as Cloudflare Worker secrets (never source code or frontend variables).
3. Add a queue consumer that forwards only opaque job IDs to the engine's authenticated worker endpoints, with bounded timeouts, idempotency, exponential retry, and DLQ handling.
4. Keep service-role keys out of the Worker unless there is a reviewed, narrowly scoped need; prefer the existing authenticated worker-secret boundary.
5. Add unit tests for duplicate delivery, transient upstream failures, permanent failures, missing configuration, message validation, and retry/DLQ behavior.
6. Verify queue metrics, worker logs, job lease fencing, tenant isolation, and a complete acceptance render before calling the system production-ready.

## Rollout order

1. Keep current Pages and Worker deployment intact.
2. Add queue resource and binding only alongside tested producer/consumer code.
3. Deploy a new Worker version with the existing AI binding and video-off variable preserved.
4. Smoke-test with a synthetic no-op message; verify one successful ack and one controlled retry/DLQ test.
5. Connect the Python engine only after its URL and worker secret are configured.
6. Run a short, non-paid acceptance workflow. Keep paid video generation disabled.

## Current status

The architecture has been audited and documented. No Cloudflare Queue has been created, no existing service has been changed, and no paid resource has been created. Queue provisioning is intentionally gated on the tested consumer and secure engine bridge so that Hifield does not accumulate unprocessed jobs.
