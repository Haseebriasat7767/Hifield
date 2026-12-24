# Hifield AWS staging deployment runbook

Last reviewed: 2026-12-24

## Deployment target

- Environment: staging only.
- Initial region recommendation: `ap-south-1` (Mumbai), subject to a latency/provider-region check.
- Candidate compute: ECS on AWS Fargate.
- Candidate edge: Application Load Balancer with HTTPS listener and a staging hostname.
- Media: private S3 bucket with block-public-access enabled, encryption, versioning and lifecycle rules.
- Secrets: AWS Secrets Manager; ECS task roles for AWS access; do not use committed .env files or long-lived AWS keys.
- Observability: CloudWatch logs, metrics and alarms.

This is a plan, not a deployment record. No AWS resources are created by this document.

## Repository findings before deployment

- The repository currently has no root `Dockerfile` or `docker-compose.yml`.
- The frontend is a Vite/React app with `npm run build`.
- The API is a FastAPI application under `engine/`; runtime dependencies are in `engine/requirements.txt`.
- The API environment template is `engine/.env.example`.
- The current template describes SQLite project/render databases and local generated-media directories. These are not safe as durable shared state on replaceable Fargate task storage.
- S3 and Redis client dependencies are present, but configuration alone does not prove durable object storage, shared database state, queue behavior or service health.
- The malware scanner endpoint and token are required by the production preflight. The scanner service itself is not part of this deployment plan and must be provisioned and tested separately.
- The production preflight checks configuration shape only and always returns `launch_allowed: false`.

## Gate 0 — Account and access

1. Create or use an AWS account owned by the project owner.
2. Secure root sign-in with MFA; do not use root for routine work.
3. Enable IAM Identity Center and create a named administrator for setup.
4. Create a separate staging deployment permission set/user after the account is ready; grant only the permissions needed for the staging resources.
5. Prefer temporary role credentials. Do not create or share long-lived access keys unless a specific automation integration requires them.
6. Set an AWS budget alert before creating paid resources.
7. Select `ap-south-1` unless provider availability or latency testing points elsewhere.

Do not share passwords, MFA codes, access keys, secret keys, recovery codes or billing details in chat.

## Gate 1 — Repository packaging and persistence (must precede ECS)

1. Add and test a multi-stage frontend build and API runtime container strategy.
2. Confirm the actual FastAPI entrypoint, bind address, port, health endpoint and startup command from the code.
3. Separate API and background-worker process roles if they have different lifecycles.
4. Replace SQLite/local generated-media assumptions with a managed/shared database and private S3 object storage before running multiple or replaceable tasks.
5. Confirm all media reads/writes use owner-scoped object keys and short-lived signed delivery where appropriate.
6. Add container, dependency and secret scanning to CI.
7. Verify the container locally and in CI before publishing it to ECR.

Do not deploy the current SQLite/local-file setup as a multi-task production-like service. A single disposable staging task can be used only for a controlled smoke test with explicit data-loss expectations; it is not the target architecture.

## Gate 2 — AWS foundation

1. Create a dedicated staging VPC with public subnets for the load balancer and private subnets for application tasks and data services.
2. Create an ECR repository for the Hifield image.
3. Create a private S3 bucket: block all public access, enable encryption, versioning, and a reviewed lifecycle policy.
4. Provision managed database and Redis only after selecting supported persistence/queue semantics in the application.
5. Store application secrets in Secrets Manager; scope task roles to the exact bucket, secret ARNs and required actions.
6. Configure CloudWatch log groups, retention, alarms and a staging budget.
7. Configure ACM TLS certificate and staging DNS before enabling external access.

## Gate 3 — ECS deployment

1. Build and push a versioned image to ECR from a reviewed Git commit.
2. Create ECS cluster and task definitions for API and workers.
3. Run tasks in private subnets; only the load balancer should accept inbound internet traffic.
4. Set task CPU/memory after measuring actual build/render workloads. Heavy FFmpeg rendering may need a separately sized worker.
5. Configure health checks, graceful shutdown, logs, autoscaling limits and deployment rollback.
6. Inject secrets from Secrets Manager; never bake credentials into images.
7. Keep staging access restricted (VPN, IP allowlist or authenticated access) until security review.

## Gate 4 — Required runtime configuration

At minimum, map the application's configuration to managed services:

- `HIFIELD_AUTH_SECRET`: unique random secret, at least 32 characters.
- `HIFIELD_WORKER_SECRET`: separate unique random secret, at least 32 characters.
- `HIFIELD_S3_BUCKET`: private staging bucket name.
- `AWS_REGION`: `ap-south-1` unless region selection changes.
- `HIFIELD_MALWARE_SCAN_URL`: HTTPS endpoint for the deployed scanner.
- `HIFIELD_MALWARE_SCAN_TOKEN`: scanner token.
- `HIFIELD_REDIS_URL`: private authenticated TLS Redis endpoint.
- `HIFIELD_PUBLIC_BASE_URL`: canonical HTTPS staging API origin.
- `HIFIELD_CORS_ORIGINS`: exact HTTPS staging frontend origin(s), never wildcard.
- Provider API keys and model IDs: add only those needed for the test and store them in Secrets Manager.

Use ECS task roles for S3 access; do not set static AWS access keys in application environment variables.

## Gate 5 — Staging acceptance

1. Run `python -m app.production_preflight --json` from the engine environment.
2. Test scanner clean, infected, malformed response, timeout and unavailable cases; ensure assets remain unavailable except after an authoritative clean verdict.
3. Test private S3 access, encryption, owner-scoped object access, signed downloads and deletion/retention behavior.
4. Test tenant isolation across projects, provider jobs, media, render jobs and worker endpoints.
5. Run one real end-to-end film from brief through generated assets, edit, audio and final render using staging provider credentials.
6. Restart tasks and verify job recovery, database persistence, queue behavior and media durability.
7. Test backups and restore; review logs, alarms, rate limits and cost controls.
8. Record results and remediate all critical/high findings before any production discussion.

## Immediate next action

Complete Gate 0 only. Once the owner confirms account access and the selected region, proceed to a narrowly scoped staging IAM permission set and budget alert. Do not create networking, databases, load balancers or ECS resources until Gate 1 packaging and persistence work is complete.
