# Hifield — AI Film Studio

Hifield is an AI-assisted film production workspace. The long-term product vision is to take a creator from an initial idea through screenplay, characters, scene planning, voice, video generation, editing and final export.

## Phase 1 foundation

This first slice establishes the product shell and UX direction:

- Responsive studio dashboard and navigation
- Project overview cards and progress indicators
- New movie project creation flow
- Search across project titles
- Workspace placeholders for story, characters and production modules
- Dark cinematic visual system with a lime accent

The project-creation form currently stores projects in browser memory only. Persistent storage, authentication and AI provider integrations are planned for subsequent implementation.

## Run locally

Requirements: Node.js 20+

```bash
npm install
npm run dev
```

Create a production build:

```bash
npm run build
npm run preview
```

## Product architecture direction

- Frontend: React + Vite
- Backend (next phase): Python + FastAPI
- Database (next phase): PostgreSQL
- Background jobs (later): Redis + worker queue
- Media pipeline (later): FFmpeg + object storage
- Model access (later): provider adapters behind a unified generation interface

## Roadmap

1. Phase 1 — product foundation and UX shell
2. Phase 2 — screenplay and story architect
3. Phase 3 — character bible and continuity memory
4. Phase 4 — scene planning and provider integrations
5. Phase 5 — voice, video generation and production queue
6. Phase 6 — timeline editor, audio mix and export

## Important

No model credentials or API keys belong in source control. Add secrets through environment variables and deployment secret managers.
