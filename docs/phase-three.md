# Phase C — Autonomous Film Production

## First delivery: one-idea pre-production

The Production Control Center now includes an autonomous film-creation entry point. The user supplies a premise and a small set of creative constraints. Hifield then:

1. Generates a structured story package.
2. Generates a character bible and world bible.
3. Breaks the premise into filmable scenes.
4. Converts the scene breakdown into a canon-aware production orchestration request.
5. Creates per-shot generation jobs using the existing persistent queue.

The flow reuses the authenticated creative workflow API and the existing platform pipeline orchestration route. It does not bypass account ownership checks.

## Explicit limitations

This delivery is the automated pre-production and queue-submission layer, not an end-to-end finished-film engine.

- The existing shot worker must be running and have a supported video provider configured before queued shots can become footage.
- Video generation remains disabled by default where no provider credentials or cost approval exist.
- Character/world bibles and story package are returned to the active UI; durable full-package artifact persistence still needs a dedicated project-scoped artifact API.
- Voice, soundtrack, sound effects, semantic continuity repair, automatic editing, and final export are not yet chained into this one-click workflow.
- Human approval remains required for creative or release decisions with material impact.

## Acceptance checks

- Frontend production build succeeds.
- Existing engine unit tests pass.
- Production Control Center shows the new one-idea workflow.
- Authenticated user can submit a premise and receive a plan ID and queued shot jobs.
- A successful queue response must not be presented as generated video or a completed film.

## Next work

1. Persist the entire production package as a project-owned artifact and expose progress/status polling.
2. Add durable autonomous workflow jobs with lease, retry, checkpoint, cancellation, and idempotency.
3. Connect background execution to scene/shot, voice, sound and continuity stages.
4. Add provider preflight and per-stage budget ceilings; stop before any unapproved paid inference.
5. Assemble and render automatically after all media and release gates pass.
6. Add authenticated end-to-end acceptance tests using test providers.

## Latest implementation update

- The autonomous creator now passes the selected Hifield project ID into the orchestration API, so production plans can be associated with the selected project.
- In Supabase-backed platform mode, the orchestration endpoint persists the production plan, creative brief, character/world bibles, shot plan, queue references, and provider-route metadata in the tenant-scoped `hifield_plan_artifacts` table.
- The film workspace can request the plan readiness endpoint and display completed, queued, and running shot counts. Queue acceptance still does not mean that media has been generated.
- CI caught an invalid escaped line break in the new React component. That syntax issue has been corrected in the latest source; a fresh full CI run is being requested before treating this change as verified.
