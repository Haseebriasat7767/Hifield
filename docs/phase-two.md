# Phase B — Persistent media and production asset lifecycle

## Goal

Make project media a dependable, authenticated part of each Hifield workspace. Phase B builds on Phase A's project-scoped workspace and focuses on private media upload, metadata registration, retrieval after refresh, safe deletion, and clear asset status.

## Scope

- Authenticate every project and asset API request with the current Supabase session.
- Keep media bytes in the private `hifield-assets` bucket; never expose the service-role key to the browser.
- Keep object keys scoped to authenticated owner and project.
- Register media metadata only after the storage upload succeeds; roll back an uploaded object if registration fails.
- Retrieve project asset metadata and short-lived signed URLs after refresh.
- Support owner-authorized deletion of an asset record and its corresponding private object.
- Validate file size, declared MIME type and file signature on the server.
- Keep malware scanning fail-closed; an unscanned file must not be described as malware-cleared.
- Preserve local-only fallback behavior only for workspace drafts, not as a claim that media is uploaded.

## Implemented in this pass

- Added a shared authenticated API request helper for project list, project creation and workspace read/write in the Studio.
- Added authenticated API requests for the Project Assets Library list and metadata-registration calls, and for all Studio API features that require a signed-in project.
- Enforced owner/project namespace validation when registering a media object key.
- Added short-lived signed download URLs when the owner lists private project assets.
- Added owner-scoped asset metadata lookup/deletion and private object deletion.
- Added repository tests for owner-scoped asset retrieval and deletion.
- The browser uploads bytes directly to the private Supabase bucket using the signed-in user's session; metadata is registered only after upload succeeds, with browser-side rollback if registration fails.
- The UI makes the lack of a configured malware scanner explicit; the separate server upload endpoint remains fail-closed when no scanner is configured.

## Acceptance criteria

- A signed-in user can create and list only their own projects.
- Workspace GET and PUT requests carry the current access token and preserve project ownership checks.
- A signed-in user can upload an accepted file to their own project; a second account cannot read or register it.
- Asset metadata is visible after refresh and a short-lived signed URL is minted on each list request; no public URL is persisted.
- Failed metadata registration removes the newly uploaded object.
- Deleting an asset removes only the selected owner's object and metadata.
- Direct browser uploads are not considered malware-scanned; production malware scanning requires a configured trusted scanner endpoint.
- Oversized, unsupported, malformed and scanner-unavailable uploads fail safely.
- CI covers ownership, object-key isolation, upload rollback and deletion behavior.

## External acceptance still required

- Authenticated browser test with two independent accounts and separate projects.
- Confirm bucket RLS and signed URL expiry against the live Supabase project.
- Exercise clean, infected, malformed, oversized and scanner-outage upload cases with a deployed scanner.
- Verify deletion and abandoned-upload cleanup against actual private objects.
- Confirm storage quotas and free-tier limits before inviting additional users.

## Exit gate

Phase B is complete only when automated tests pass and live two-account upload, retrieval, isolation and deletion acceptance tests pass. Code or CI success alone is not a production release approval.

## Cost boundary

Keep the current private Supabase bucket and free-tier-compatible upload limits. Do not enable paid inference, paid storage expansion, paid workers or billing without explicit approval.
