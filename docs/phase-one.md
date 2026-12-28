# Phase A — Foundation completion

## Goal

Provide a dependable project workspace for the first creative-production stages: project creation, Story Architect, screenplay structure, scene planning, shot planning, storyboard archive and editing timeline. This phase establishes the project data boundary and reliable draft recovery; it does not claim that video generation or final rendering is production-ready.

## Implemented foundation

- Studio navigation, project cards, project search and responsive layouts.
- Project creation through the Hifield API, with a local fallback.
- Story package generation through the Hifield API.
- Three-act screenplay structure drafting.
- Character and world bibles.
- Scene breakdown, shot planning and storyboard archive workflows.
- Timeline clip arrangement and edit-decision-list export.
- Project workspace API synchronization for story, characters, worlds, scenes, shot plans, storyboard archive, media references, generated job references, audio cues and timeline state.
- Project-scoped local draft cache for Story Architect, screenplay, characters, worlds, scenes, shot plans, storyboards and timeline.
- Workspace restoration merges server state with that project's local draft cache, preserving local work when the API is temporarily unavailable.
- Autosave is gated until the selected project's workspace has loaded, preventing a previous project's in-memory state from being written into the newly selected project.
- The project cache is keyed by project ID, preventing the old single-browser global draft keys from mixing work across projects.

## Reliability and data boundaries

- Never mark a project workspace as loaded before the selected project has resolved.
- Keep local draft recovery available when the API cannot be reached.
- Keep project-specific drafts separate.
- Do not treat a local draft as proof that server persistence or cross-device synchronization succeeded.
- Do not treat an edit-decision-list export as a rendered movie.
- Do not report provider generation as available unless the provider is connected, enabled and verified.

## Acceptance criteria

- Frontend production build succeeds.
- Engine and API unit tests pass.
- Creating a project establishes a project ID and selects that project.
- Switching projects loads that project's workspace without leaking the previous project's draft.
- Refreshing or temporarily losing API connectivity restores the current project's local draft.
- Story package and screenplay structure can be created and retained.
- Scene breakdowns, shot plans and storyboard records remain associated with the active project.
- Timeline edits survive refresh and can be exported as an EDL.
- UI labels distinguish saved/synced state from local-only recovery.
- Manual authenticated acceptance testing confirms server persistence and project isolation.

## Known acceptance limitation

The repository CI can validate builds and automated engine tests, but it cannot prove authenticated browser storage, cross-account isolation or real provider inference without a test account and live acceptance session. Those checks remain separate release gates.

## Phase A exit gate

Phase A is complete only after the CI run for the final commit succeeds and the project-switch, refresh/recovery and server-sync acceptance scenarios pass. Until then, mark Phase A as implementation-complete but acceptance-pending.

## Explicitly outside Phase A

- Production video inference and provider billing.
- Semantic face/identity recognition.
- Full automatic film assembly and final rendering.
- Hosted persistent Python/FFmpeg worker.
- Commercial billing and subscription management.
