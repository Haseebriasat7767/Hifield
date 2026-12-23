# Hifield — Original AI Film Studio

## Live Facial Performance Preview & Calibration Studio

- The Character Reconstruction Studio provides neutral, smile, anger, sadness, surprise and speech expression presets, plus a bounded intensity slider.
- The interactive GLB viewer applies available facial morph targets live and clears controls not used by the selected preset so old expressions do not remain stuck.
- Users can apply a preview expression to the multi-character Digital Actor Stage and save an explicitly approved character profile in browser-local storage. The profile is attached to that character's stage asset and overrides the authored facial track for the previewed character.
- Profile format: `hifield_facial_profile_v1`, with character name, preset, intensity, channel values, approval flag and local save timestamp. Profiles are local to the browser; server-side account synchronization/versioning is not implemented yet.
- This is a morph-target preview, not facial motion capture or automatic deformation calibration. Unsupported morphs remain visually unchanged; provider rigs may contain no facial blendshapes. The Stage and viewer must be tested with the actual GLB in a supported browser/WebGL environment before production use. No GLB, source animation or screenplay is modified.


## Character-Specific Facial Intelligence & Rig Calibration

- Rig compatibility inspection reads glTF 2.0 mesh primitive morph targets and names from `mesh.extras.targetNames`; unnamed targets receive stable mesh/index labels.
- A character-specific calibration report maps discovered morph names to Hifield facial channels, including common ARKit-style left/right targets, and reports channel coverage, core-control gaps and ambiguous matches.
- Calibration profiles support bounded expression, left-side and right-side gains. The report is surfaced in the Character Reconstruction Studio beside skeleton compatibility results.
- The analysis is non-destructive: it does not modify the GLB, invent missing blendshapes or claim a morph visibly works. Morph names and GLB structure cannot establish vertex deformation, target ranges, expression quality or anatomical correctness.
- For targets without `mesh.extras.targetNames`, generated names are placeholders and will not map to semantic channels. Inspect actual expression deformations before approving a production character. Automatic deformation calibration and persistent approved profiles are not yet implemented.


Hifield is being built as an independent creative-production platform. Hifield owns the project workflow, creative orchestration, structured story data, continuity rules, production state and media pipeline. Model providers are adapters behind the engine rather than the product itself.

## Film-Level Story Intelligence
- New authenticated plan endpoint `POST /api/v1/platform/pipeline/plans/{plan_id}/story-intelligence` combines the latest director shot sequence, five-frame semantic shot analyses and saved dialogue timing into a persistent film-level story-flow report. `GET .../story-intelligence` retrieves the latest report and marks it stale if source footage changes.
- Maps shot-level advisory beat labels (orientation, goal/disruption, escalation, payoff/confrontation, resolution, reaction, dialogue or unclassified), ordered scene flow, visual-tone evidence, runtime and dialogue overlap.
- Flags possible repeated scene functions, beat variety concerns, unobserved escalation/resolution/orientation cues and missing visual evidence. Every finding includes affected scenes/shots and a recommendation for human review.
- Beat labels are keyword-driven, not causal screenplay comprehension. A missing label does not prove a story beat is absent; model descriptions are not objective emotional or narrative truth. No footage, EDL, shot order or cut is modified.

## AI Cinematic Intelligence & Best-Shot Selection
- The plan-level semantic review now samples five ordered frames (10%, 30%, 50%, 70%, 90%) from each completed shot, up to 20 shots per review, and asks the configured vision model to assess visible action progression, subject/object persistence, composition, lighting, story function and alignment with the shot plan.
- Produces a deterministic advisory shortlist ranked from metadata alignment (40%), readability (30%), composition clarity (15%) and sampled temporal coherence (15%). Each component and rationale is shown so editors can challenge the ranking.
- Scene summaries include visual-tone and movement-progression sequences. The report remains tied to the plan's source-media manifest and is marked stale if footage changes.
- This is sparse multi-frame reasoning, not dense action recognition, biometric identity tracking, objective emotion detection or automatic best-take truth. Use the separate motion tracking/re-identification tools for track evidence; review original footage before selecting shots. No EDL or source clip is changed.
- Requires FFmpeg/ffprobe, Pillow, a configured `HIFIELD_API_KEY` and vision-capable `HIFIELD_VISION_MODEL`. One vision request is made per shot, up to 20 requests per review.

## Semantic Film Understanding
- New authenticated `POST /api/v1/platform/pipeline/plans/{plan_id}/semantic-review` and `GET .../semantic-review` endpoints analyze completed shots using the configured vision-language model.
- Extracts one representative midpoint frame per shot (maximum 20 shots per review) and reports visible subjects/action, composition, lighting/color, visual tone, possible story function, planned-metadata alignment, readability and concerns.
- Results are grouped by scene, persisted per user/plan and marked stale when the source-media manifest changes. The Film Pipeline Console shows representative frames and per-shot findings.
- Requires FFmpeg/ffprobe, Pillow, a configured `HIFIELD_API_KEY`, and a vision-capable `HIFIELD_VISION_MODEL`.
- Limitations: a single still per shot cannot establish motion, full scene events or performance arcs; visual tone/story function are model interpretations; scores are advisory; no footage or EDL is modified. A review failure on one shot is reported without hiding successful analyses.

## AI Director — Dialogue-aware Final Cut
- New authenticated `POST /api/v1/platform/pipeline/plans/{plan_id}/final-cut-review` endpoint builds an advisory editorial report from the latest source-matched director review and saved dialogue assets.
- Groups shots by scene, classifies broad story beats from shot-plan metadata, checks dialogue asset overlap against shot timing, and proposes hold / review-trim / review-extend decisions with conservative trim suggestions.
- Integrated into the Film Pipeline Console as the AI Director · Final Cut panel.
- The report is decision support only: it does not modify EDLs, source footage, dialogue timing or approved cuts. Re-run director and release reviews after any manual edit.
- Limitations: beat labels are keyword-based, dialogue timing relies on asset start/duration metadata rather than phoneme alignment, and all trims require human review against actual footage.

## Current capabilities

### Studio frontend
- Responsive cinematic React + Vite workspace
- Project creation synced to the persistent project API when the engine is online, with a browser-local fallback
- Active project switcher connects each workspace to its own saved story, characters, worlds, scenes, shot plans, storyboard prompts, media/voice/video asset metadata, sound plan/cues and edit timeline; workspace changes autosave to the project's SQLite record
- Story brief builder
- Editable three-act screenplay structure workspace
- Character Intelligence workspace with character DNA inputs, cast-bible generation, visual identity and voice profiles, continuity details, and browser-local character archive
- World Intelligence workspace with world DNA inputs, world-bible generation, location design, cultures, rules, visual motifs, continuity constraints and browser-local world archive
- Scene Intelligence workspace connected to the scene-breakdown workflow, using approved story, character and world context; scene archive, continuity details, JSON copy and export
- Director's Workbench connected to shot-design and storyboard-prompt workflows; visual language and coverage controls, shot-by-shot camera/lighting/performance specs, continuity locks, storyboard frame prompts and browser-local archives

### Media Generation (first live image adapter)
- Server-side image-generation endpoint and Media Lab workflow
- Images API adapter with configurable `HIFIELD_IMAGE_MODEL` (default `gpt-image-1`)
- Generated PNGs stored in `engine/generated` and served from `/media`
- Supports landscape, square and portrait sizes plus low/medium/high quality
- API credentials remain server-side; this adapter generates still images only, not video or audio

### Video Generation (first asynchronous provider adapter)
- Video Lab submits asynchronous jobs to Replicate using `HIFIELD_VIDEO_MODEL` (`owner/name` slug)
- Job state is persisted locally and can be refreshed from the provider
- Completed MP4 output is downloaded into `engine/generated/videos` and served through `/media/videos`
- Supports text-to-video and optional image-guided input, duration and aspect-ratio controls
- Video model input schemas vary; the adapter sends `prompt`, `duration`, `aspect_ratio` and optional `image`. Choose a Replicate model that accepts these fields or adapt the provider mapping.
- This is an external model adapter, not a Hifield-trained video foundation model. Local filesystem job storage is for development, not multi-instance production.

### Voice & Audio Generation (first speech adapter)
- Voice Studio generates dialogue and narration as MP3 using the configured speech endpoint.
- Selectable voice identity and performance instructions; generated takes appear in a browser-local audio library with playback.
- Uses `HIFIELD_API_KEY`, `HIFIELD_API_BASE` and `HIFIELD_AUDIO_MODEL` (default `gpt-4o-mini-tts`); audio files are stored under `engine/generated/audio` and served through `/media/audio`.
- This first slice is speech synthesis only. Dialogue generated for a production plan can be placed on the EDL audio track with measured MP3 duration when FFprobe is available. Music composition and sound-effect audio generation are not implemented; existing local music assets can be attached to a plan and mixed by the FFmpeg renderer.

### FFmpeg Render Engine (initial local worker)
- Server-side asynchronous render API: `POST /api/v1/render` and `GET /api/v1/render/{job_id}`.
- Validates Hifield EDL input and restricts source media to existing files under the local `engine/generated` media library; remote URLs and arbitrary filesystem paths are not fetched.
- FFmpeg assembles video and still-image clips into H.264 MP4, normalizes frame size/rate, supports cross-dissolve, fade-through-black and dip-to-white transitions, burns clip subtitle text where FFmpeg has libass support, and mixes voice clips with volume, delay and fade controls.
- Render output is saved under `engine/generated/renders` and served at `/media/renders/{job_id}.mp4`.
- Configure FFmpeg and worker settings with `HIFIELD_FFMPEG_PATH`, `HIFIELD_RENDER_TIMEOUT`, `HIFIELD_RENDER_PRESET` and `HIFIELD_RENDER_CRF` in `engine/.env`.
- Install FFmpeg with libass support on the engine host (Ubuntu/Debian: `sudo apt-get update && sudo apt-get install -y ffmpeg libass-dev`). Verify with `ffmpeg -version` before starting the API. Render jobs use a SQLite-backed single-host queue with restart recovery and bounded manual retries. Configure `HIFIELD_RENDER_DB`, `HIFIELD_RENDER_POLL_INTERVAL` and `HIFIELD_RENDER_MAX_ATTEMPTS`. The worker runs in the API process; use one API worker per database until distributed worker leasing is implemented. Original audio embedded in source video is not yet mixed, and the current browser editor still uses localStorage for its timeline.
- Rendering is not claimed as live-tested in this repository environment.


### Plan-scoped continuity release gate
- Each authenticated production plan can store up to 12 canonical identity references using local `/media/` images through `POST /api/v1/platform/pipeline/plans/{plan_id}/identity-references`.
- `POST /api/v1/platform/pipeline/plans/{plan_id}/continuity-review` waits until every shot is complete, then runs the existing sampled-frame continuity supervisor against the plan references for every shot. The report is stored per account and plan.
- A completed scan remains `awaiting_human_approval`. The owner must inspect the report and call `POST /api/v1/platform/pipeline/plans/{plan_id}/continuity-review/approve` with an explanatory note. If flags exist, the request must explicitly acknowledge them. Updating identity references resets previous reviews.
- Plan assembly is blocked until the latest continuity review is approved. Readiness now reports reference count, review state and the correct next action.
- This is a human release gate over sampled-frame screening, not automatic proof of identity continuity.
- A continuity scan fails closed if a canonical image cannot be read or compared; missing comparison data is never treated as a clean pass. It requires canonical local reference images and FFmpeg/ffprobe; unsampled changes may be missed. Do not treat a clean report as guaranteed correctness.

### Film Editor (editable timeline foundation)
- Browser-local editable timeline with a media bin for completed Video Lab clips, Voice Studio takes and Media Lab stills.
- Separate video/image and dialogue/audio lanes, plus approved Soundstage cue references.
- Clip inspector supports track assignment, source trims, transition metadata, volume, fades and subtitle/editorial text.
- Reorder clips, preview selected source media and export a structured Hifield EDL JSON.
- The editable timeline submits EDLs to the FFmpeg render API and can retrieve completed MP4 output. Project metadata now syncs through the persistent project API; timeline state and existing character/world/scene archives remain browser-local pending migration into project-scoped asset records.

### Semantic Visual Quality Review (opt-in vision model)
- Optional plan-level semantic review is integrated into the visual quality preflight. Enable with `HIFIELD_QUALITY_VISION_ENABLED=true`; it is disabled by default to avoid unexpected API charges. Configure `HIFIELD_API_KEY`, `HIFIELD_API_BASE` and a vision-capable `HIFIELD_VISION_MODEL`. Set `HIFIELD_QUALITY_VISION_MAX_SHOTS` (0–40, default 20) to bound per-review calls.
- For each eligible shot, FFmpeg extracts three representative frames (20%, 50%, 80%). The configured OpenAI-compatible vision model reviews visible anatomy/geometry artifacts, object and prop consistency, scene/action alignment, framing and composition. Results include a cautious summary, confidence, composition notes and advisory findings with frame indices and recommendations.
- Semantic review is advisory only: model findings are never marked critical, never independently block export and never replace the deterministic technical checks or human approval. Provider or frame-extraction failures are reported as unavailable without disabling the deterministic review. The report includes provider token usage when returned.
- This is sparse three-frame inspection, not continuous video understanding. It can miss brief defects, misunderstand stylized imagery, or mistake perspective, occlusion, motion blur and intentional design for defects. Review the original footage before repairing or approving. Vision API charges may apply when enabled.

### AI Visual Quality Supervisor (temporal technical preflight)
- Authenticated plan endpoints: `POST/GET /api/v1/platform/pipeline/plans/{plan_id}/quality-review` and `POST .../quality-review/approve`.
- Requires all shots to finish. FFprobe validates each local video stream, duration, dimensions, aspect ratio, frame rate and audio-stream presence. FFmpeg extracts up to 240 frames per shot (up to 1 fps, with at least three samples for short clips); Pillow measures black-pixel ratio, luminance, saturation, edge detail, high-frequency residual, edge-centroid composition proxies and adjacent-frame differences.
- Detects likely black frames, blur, high-frequency noise/grain, alternating exposure flicker, large temporal brightness changes, abrupt frame-change spikes, low resolution and shot-to-shot average luma/saturation jumps, source aspect-ratio mismatches and frame-rate cadence mismatches. Reports a heuristic 0–100 technical score, sample counts, temporal metrics and actionable recommendations.
- Human approval requires a review note and is bound to the exact shot job versions, media URLs, file sizes and modification timestamps. If a shot job or underlying media file changes after review, approval/assembly is rejected until a fresh review is completed. Critical black-frame findings cannot be waived. Film assembly requires both continuity and visual-quality approvals.
- The edge-centroid metric is a composition proxy, not subject detection or semantic composition understanding. Coarse whole-frame translation estimates can suggest camera shake, but cannot reliably distinguish camera movement from actor movement or edits. Optional dense Farneback optical flow (install `engine/requirements-quality-advanced.txt`) estimates dominant global motion, local motion residual, motion coherence, high-percentile flow and frame-to-frame motion jitter. Flow is calculated on 160×90 grayscale samples and is reported as unavailable when the optional dependency is absent. This is diagnostic only: it does not perform optical-flow stabilization, dense character motion capture, learned noise classification, semantic artifact recognition or calibrated color science.
- Temporal sampling is capped at 240 frames per shot, so brief defects between samples can be missed. Thresholds may flag intentional grain, cuts, lighting changes, fades or creative exposure effects. Scores are technical screening indicators, not an objective measure of cinematic quality. Human inspection remains required.
- Requires FFmpeg, ffprobe and Pillow on the engine host. Dense optical-flow metrics additionally require the optional OpenCV/NumPy dependency file.

### Film Finishing Engine (initial per-shot grade controls)
- Each video/image EDL clip accepts bounded brightness (-0.2 to 0.2), contrast (0.5 to 2.0), saturation (0 to 2.0), gamma (0.5 to 2.0) and sharpening (0 to 1) controls.
- FFmpeg applies the grade independently to each shot before scaling, padding and transition assembly. Neutral defaults preserve the source appearance; sharpening is optional.
- This is a manual per-shot correction foundation, not automatic shot matching, scene-referred color management, ACES, LUT management, HDR mastering or a calibrated display pipeline.
- Automatic stabilization, optical-flow retiming, shot-to-shot color analysis, scopes and visual quality scoring are not implemented in this milestone. Review output on a calibrated display before delivery.
- Tests cover schema acceptance, neutral defaults, filter construction and defensive clamping.

### Professional Audio Mixing & Mastering (first automated FFmpeg mix)
- Render EDL audio roles are preserved as dialogue, music, sound effects and ambience; soundtrack assets can opt into dialogue-aware ducking.
- The renderer groups dialogue separately, applies FFmpeg sidechain compression to duckable music/effects while dialogue is present, then combines the stems.
- Final audio receives EBU-style loudness normalization targeting -16 LUFS integrated, 11 LU loudness range and -1.5 dBTP true peak, followed by a safety limiter. This is a general web/video delivery preset, not a broadcast-specific mastering certification.
- Per-clip volume, timeline delay and fade-in/fade-out are applied before mixing. Original source audio from generated video clips is not yet automatically included.
- Ducking is a fixed sidechain-compression profile, not speech-aware dynamic automation with per-word envelopes. Review the exported mix on headphones and speakers before release.

### Soundstage (sound-design planning workspace)
- Soundstage calls the existing `sound_plan` creative workflow using the story brief, available scene breakdown, shot design, character voice profiles and generated voice-take metadata.
- Produces a scene-linked cue board for music, ambience, foley, sound effects and silence, plus recurring sonic motifs and mix strategy.
- Cue approvals are saved locally; the cue sheet can be copied or exported as JSON.
- This milestone creates production plans and generation prompts only. It does not render original music or sound-effect audio, mix tracks or synchronize audio to video yet.

### Persistent Project Database (initial backend)
- SQLite project records with title, description, genre, format, lifecycle status and structured project data.
- Project CRUD endpoints: `POST/GET /api/v1/projects`, `GET/PATCH/DELETE /api/v1/projects/{project_id}`.
- Project asset catalog endpoints: `POST/GET /api/v1/projects/{project_id}/assets` for characters, worlds, scenes, shots, storyboards, images, video, audio, documents and renders.
- Project workspace persistence: `GET/PUT /api/v1/projects/{project_id}/workspace` stores and restores the active creative workspace as structured project data.
- Continuity Intelligence stores canonical facts for characters, locations, props, costumes, vehicles, creatures, world rules and relationships. Facts can be canon, proposed or retired, with structured attributes and duplicate protection.
- Continuity API: `GET/POST /api/v1/projects/{project_id}/continuity`, `PATCH/DELETE /api/v1/projects/{project_id}/continuity/{fact_id}`, and `GET /api/v1/projects/{project_id}/continuity/context`.
- Creative workflow requests that include `context.project_id` automatically receive approved canonical facts and continuity instructions in their model context. The current UI passes the active project ID to character, world, scene, shot, storyboard and sound workflows; approved canon is also appended to image, video and speech generation prompts where the corresponding provider is configured.
- Project and asset metadata survive browser refreshes and backend restarts. Media bytes remain in the existing local media store; browser localStorage archives are not migrated automatically and cloud object storage is not included.
- Configure the database file with `HIFIELD_PROJECT_DB` (default `generated/hifield_projects.sqlite3`).

### Visual Consistency Engine (first deterministic comparison slice)
- Visual Consistency workspace compares two local image assets for a named character, costume, prop, location or other production reference.
- `POST /api/v1/visual/compare` calculates a 64-bit difference-hash similarity and coarse RGB histogram similarity, returning a weighted score, component scores, a review verdict and explicit limitations.
- Accepts only existing local `/media/...` image URLs; remote URLs are not fetched. Images are capped at 20 MB. Install Pillow through `engine/requirements.txt`.
- This is a deterministic low-level image comparison signal, not face recognition, semantic identity verification or proof that two images depict the same entity. Framing, lighting, pose and crop can change scores; similar but different subjects may score highly. Human approval remains mandatory.

### Character Identity Engine (project-scoped reference library)
- Save canonical visual identity profiles for characters, costumes, props, locations, vehicles and creatures, each with a local reference image, notes and structured visual attributes.
- Profiles are project-scoped, versioned and stored in SQLite. Duplicate active profile names are rejected; profiles can be updated or deleted.
- Compare a candidate image against a saved profile reference. Each comparison is recorded with its score, verdict, candidate URL and full report; up to 100 recent project checks are returned.
- A candidate only becomes the new canonical reference after an explicit human approval action. Promotion increments the profile version; Hifield never silently changes canon from a similarity score.
- API: `GET/POST /api/v1/projects/{project_id}/visual-profiles`, `PATCH/DELETE /api/v1/projects/{project_id}/visual-profiles/{profile_id}`, `POST /api/v1/projects/{project_id}/visual-profiles/{profile_id}/compare`, and `GET /api/v1/projects/{project_id}/visual-checks`.
- This is a reference-management and low-level image-comparison workflow, not semantic face recognition, automated costume segmentation or frame-by-frame video identity tracking. Candidate frames must currently be supplied as local image assets.

### Automatic Video Continuity Supervisor (sampled-frame screening)
- `POST /api/v1/projects/{project_id}/video-continuity/scan` accepts a local completed video URL, sample interval (1–30 seconds) and similarity threshold. FFprobe reads duration; FFmpeg extracts up to 30 representative JPEG frames from videos up to 15 minutes / 2 GB.
- Each sampled frame is compared against every active project visual identity profile using the existing perceptual-hash and coarse RGB histogram screening method. The report includes frame timestamps, extracted frame URLs, per-profile scores, flagged comparisons and limitations.
- Scan reports are persisted in the project SQLite database. `GET /api/v1/projects/{project_id}/video-continuity/scans` returns the latest 50 reports.
- Requires FFmpeg and ffprobe installed on the backend host and available on PATH (or configured via `HIFIELD_FFMPEG_PATH`).
- This is sampled-frame low-level similarity screening, not semantic face/object recognition or confirmed identity tracking. It can produce false flags and false reassurance; unsampled moments can be missed. Human review remains required. It does not automatically regenerate shots or modify canon.

### Shot Repair & Regeneration (human-approved replacement workflow)
- Flagged frames in the Automatic Video Continuity Supervisor can open a repair workbench for the matching project identity profile.
- The repair request carries the project, scan ID, sampled frame index/timestamp, selected canonical visual profile, editable shot direction, duration and aspect ratio to `POST /api/v1/projects/{project_id}/shot-repairs`.
- The backend validates that the visual profile belongs to the active project, adds the canonical identity description and structured attributes as explicit prompt constraints, then submits a new asynchronous job through the configured Replicate video adapter.
- Replacement clips appear in the repair review list. A completed clip is not automatically substituted: a human must review it and explicitly approve it before Hifield adds it to the Film Editor V1 timeline.
- The endpoint returns repair metadata with the video job; job/approval metadata is retained in the project's browser workspace via the existing video-job workspace persistence.
- Important limitation: the sampled frame is used as a repair locator and timestamp. The current provider adapter does not upload local frame pixels as a conditioning image, so regeneration is prompt-guided with canonical identity notes rather than true frame-to-video inpainting or pixel-level repair. Configure a compatible video model and provider credentials; provider charges may apply.
- Similarity flags are heuristic only. Review the generated replacement against the original sequence before approval. No automatic canon changes or silent timeline replacement occur.

### Hifield Engine API (new foundation)
- Python + FastAPI service in `engine/`
- Provider-independent adapter boundary (currently an OpenAI-compatible chat API adapter)
- Secure environment-based model credentials
- Typed creative brief and character inputs
- Structured story-package generation endpoint
- Multi-workflow creative endpoint for character bibles, world bibles, scene breakdowns, shot design, storyboard prompts, voice scripts, sound plans, video prompts, edit decision lists and production plans
- Story package contract covering logline, creative identity, world bible, character arcs, three-act structure, scene outline, screenplay sample, continuity ledger and production notes
- Health endpoint reports whether a provider is configured without exposing credentials

## Run the frontend

Requirements: Node.js 20+

```bash
npm install
npm run dev
```

## Run the engine backend

Requirements: Python 3.10+

```bash
cd engine
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Edit `engine/.env` and set:
- `HIFIELD_API_BASE`: provider API base URL, ending before `/chat/completions`
- `HIFIELD_API_KEY`: secret API key
- `HIFIELD_MODEL`: model identifier supported by that provider
- `HIFIELD_IMAGE_MODEL`: image model supported by the configured Images API (default `gpt-image-1`)
- `HIFIELD_VIDEO_API_BASE`: Replicate API base (default `https://api.replicate.com`)
- `HIFIELD_VIDEO_API_KEY`: Replicate API token (separate from image API key)
- `HIFIELD_VIDEO_MODEL`: Replicate model slug in `owner/name` format; use a model compatible with the adapter input fields
- `HIFIELD_VIDEO_DIR`: local video/job storage folder (default `generated/videos`)
- `HIFIELD_AUDIO_MODEL`: speech model supported by the configured audio speech endpoint (default `gpt-4o-mini-tts`)
- `HIFIELD_CORS_ORIGINS`: comma-separated frontend origins
- `HIFIELD_PROJECT_DB`: SQLite project/asset catalog path (default `generated/hifield_projects.sqlite3`)
- `HIFIELD_RENDER_DB`: SQLite render-job database path (default `generated/renders/hifield_jobs.sqlite3`)

Start the API from the `engine` directory:

```bash
uvicorn app.main:app --reload --port 8000
```

API documentation is available at `http://localhost:8000/docs`.
Health check: `GET http://localhost:8000/health`.
Story package: `POST http://localhost:8000/api/v1/story/package`.
Speech generation: `POST http://localhost:8000/api/v1/media/speech`.
Video submit: `POST http://localhost:8000/api/v1/media/videos`; refresh: `POST http://localhost:8000/api/v1/media/videos/status` with `{ "job_id": "..." }`.
Studio workflow: `POST http://localhost:8000/api/v1/studio/run` with a `task` value such as `character_bible`, `world_bible`, `scene_breakdown`, `shot_design`, `storyboard_prompts`, `voice_script`, `sound_plan`, `video_prompts`, `edit_decision_list` or `production_plan`.

Example request:

```json
{
  "premise": "A remote mountain community receives radio messages from a future that may never happen.",
  "genre": "Science fiction thriller",
  "format": "Feature film",
  "tone": "Atmospheric and emotionally grounded",
  "target_audience": "Adult",
  "language": "English",
  "duration_minutes": 110,
  "creative_constraints": ["Avoid a predictable chosen-one plot"],
  "characters": [
    {
      "name": "Mara",
      "role": "Protagonist",
      "goal": "Find the source of the transmissions",
      "flaw": "She refuses to trust anyone",
      "backstory": "A former emergency radio operator"
    }
  ],
  "include_screenplay_sample": true
}
```

If no model key and model name are configured, the API returns a clear configuration error. The engine does not pretend to generate AI content while unconfigured.

## Architecture direction

- Frontend: React + Vite
- API: FastAPI
- Creative orchestration: Hifield-owned services and typed contracts
- Model access: replaceable provider adapters
- Persistence: SQLite project and asset catalog implemented as a single-host foundation; PostgreSQL, project versions and generation records remain next
- Memory: project-scoped canonical continuity facts with status, typed entities and workflow context injection implemented as an initial structured retrieval layer; semantic retrieval, conflict detection and versioned approvals remain next
- Jobs: SQLite-backed single-host render queue with retry and restart recovery; distributed queue, cancellation and granular progress remain future work
- Media (next): object storage, FFmpeg render workers and proxy assets
- Generation domains (next): image, video, speech, music and sound adapters
- Editing (next): editable shot/clip timeline, audio lanes, subtitles and export presets

## Roadmap

1. Studio UX and project foundation — implemented initial slice
2. Story Architect and screenplay structure — local drafting slice implemented
3. Hifield Engine API and structured creative generation — API foundation and ten workflow contracts added; configure a provider to generate
4. Character and World Intelligence frontends connected to their workflows; project/asset persistence and project workspaces implemented; Continuity Intelligence now stores approved canon and injects it into project-aware creative workflows
5. Scene Intelligence frontend connected to scene breakdown generation
6. Director's Workbench connected to shot design and storyboard prompt generation; shot design and storyboard prompt generation implemented; first live still-image adapter added in Media Lab
7. Media Lab image generation and Video Lab async job adapter — implemented initial slices; provider-specific model compatibility must be configured
8. Voice Studio speech synthesis — initial adapter and MP3 asset library implemented
9. Soundstage — scene-aware sound design plan and cue board implemented; standalone music/SFX generation adapters remain next
10. Production queue, retries and progress events
11. Film Editor and FFmpeg render engine — editable browser timeline, EDL export, asynchronous local FFmpeg worker, MP4 output, transitions, subtitle burn-in and voice-track mixing implemented as an initial development slice
12. SQLite durable render queue and restart recovery — implemented initial single-host slice; project/asset catalog API added; next: worker isolation, granular FFmpeg progress, project versions and source-video audio mixing
13. Authentication, collaboration, billing, usage metering and deployment hardening

## Security and limitations

- Never commit real API keys. Keep them in `engine/.env` or a deployment secret manager.
- The current adapter supports providers exposing the OpenAI-compatible chat completions API. It is not yet a proprietary foundation model.
- The current workflow contracts produce text/JSON plans and prompts. Video and speech use external provider adapters; music and sound-effect rendering plus FFmpeg mixing still require their own adapters/workers. The image and speech adapters call configured external APIs; they are not Hifield-trained foundation models.
- The current API is a development foundation: project/asset metadata persistence is implemented as a single-host SQLite API; browser archive migration, authentication, rate limiting, audit logs and production deployment hardening remain future work. The render queue persists job state in SQLite on one host; it is not a distributed multi-host queue.
- Story Architect, Character Intelligence and World Intelligence are wired to the story-package, character-bible and world-bible endpoints. The browser needs network access to the API; configure CORS origins and the Vite API URL for your deployment. Character archive persistence is currently browser-local; server-side project memory is not yet implemented.
- Generated image files are stored on the backend filesystem for development. Use persistent object storage before deploying multiple workers or ephemeral hosting. No runtime or production build test is claimed by this repository update.


### Image-conditioned shot repair (continuity improvement)
- Shot repair now passes the exact flagged FFmpeg-extracted frame to the configured Replicate model as its image-conditioning input, rather than submitting text-only regeneration.
- Configure `HIFIELD_PUBLIC_BASE_URL` as the public HTTPS origin for the Hifield API/media server. The provider must be able to fetch `{HIFIELD_PUBLIC_BASE_URL}/media/continuity_frames/...`; localhost URLs are not reachable by Replicate.
- The selected canonical profile's description and structured visual attributes remain in the prompt. The current generic adapter has one image input, so the flagged frame is the conditioning image; the canonical reference image is represented textually. Models with dedicated multi-image/reference inputs need a model-specific adapter mapping.
- This is image-to-video continuation from the flagged frame, not masked video inpainting or guaranteed identity correction. It regenerates a replacement clip; it does not edit pixels in the original clip. Provider model schemas and visual quality vary.
- Replacement clips remain unapproved until a human reviews them. Automated similarity is not semantic identity verification. FFmpeg/ffprobe and a publicly reachable HTTPS deployment are required for the full workflow.


### Advanced multi-reference shot repair
- Shot repair uses a dedicated Kling Video 3.0 Omni adapter (`HIFIELD_VIDEO_REPAIR_MODEL`, default `kwaivgi/kling-v3-omni-video`) rather than the generic one-image video adapter.
- It extracts an 8-second-or-shorter segment around the flagged timestamp as the base video, plus neighboring boundary stills and the canonical identity reference image. The model receives the source segment as `reference_video` with `video_reference_type=base` and multiple `reference_images`, enabling edit-in-place motion preservation and multi-image identity/context conditioning.
- Requires a public HTTPS `HIFIELD_PUBLIC_BASE_URL` reachable by Replicate, FFmpeg/ffprobe, and a model/account that supports Kling Video 3.0 Omni inputs. The adapter is explicit and does not silently fall back to generic video generation.
- A replacement evaluation endpoint samples opening, middle and closing frames and compares them to the canonical profile and neighboring context stills. It returns screening scores, not semantic recognition or a guarantee of identity. Human approval remains mandatory.
- Model documentation: https://replicate.com/kwaivgi/kling-v3-omni-video/readme . The model accepts reference video and up to 4 reference images when a reference video is supplied; clips are limited to 15 seconds and reference video to 3–10 seconds.


### Semantic visual continuity evaluation

Replacement-shot evaluation now supplements the perceptual-hash/colour screen with a configurable vision-language model. It compares sampled replacement frames with the approved identity reference and reports a semantic identity verdict, confidence, visible-face status, stable traits, differences, and camera/lighting changes. Camera angle, crop, pose, exposure and lighting changes are explicitly not sufficient on their own to call an identity mismatch. An uncertain model result is not treated as a confirmed mismatch; failed semantic requests fall back to the existing perceptual screen for that comparison.

Configure `HIFIELD_API_KEY`, `HIFIELD_API_BASE`, and `HIFIELD_VISION_MODEL` (default: `gpt-4o-mini`, which must support image inputs). The health endpoint reports semantic vision readiness. The evaluator sends resized local reference/frame images to the configured model provider, so review your provider's data handling terms before enabling it. Semantic scores are probabilistic, can be wrong, and are not biometric face recognition. Neighbor-boundary checks still use low-level visual similarity. Human approval remains mandatory.


### Temporal continuity analysis

The API exposes `POST /api/v1/projects/{project_id}/temporal-continuity/evaluate` with a `video_url` in the local `/media/` library. Hifield samples five chronologically ordered frames and asks the configured vision model to assess identity persistence, screen-position trajectory, costume/prop state, scene geography and possible discontinuities while considering camera movement, edits, occlusion and lighting as explanations. Analysis is bounded to four active identity profiles per request. This is sampled-frame reasoning, not dense optical-flow or object tracking; fast motion and events between samples can be missed. Human review remains required.


### Character motion tracking and spatial continuity

The optional local tracking engine uses Ultralytics YOLO detection with ByteTrack association to extract subject bounding boxes, normalized center positions, observation times, confidence values and per-track screen-space displacement. Reports are saved as JSON under the project's media tracking-reports folder and can be listed through `GET /api/v1/projects/{project_id}/motion-tracking/reports`. Run tracking with `POST /api/v1/projects/{project_id}/motion-tracking/track` and `video_url`, `sample_fps` (0.25–5), `confidence` and `max_frames` (10–1200).

Install this optional feature separately with `pip install -r engine/requirements-tracking.txt`; PyTorch and YOLO weights can be large, and the first run may download the configured model. Set `HIFIELD_TRACKING_MODEL` to choose another Ultralytics-compatible detection model (default `yolo11n.pt`). FFmpeg/ffprobe and a locally accessible Hifield `/media/` video are still required by the video-path resolver.

Track IDs are temporary within a single clip. They are not verified character identities and may switch after cuts, occlusion or similar-looking subjects. This milestone provides object detection and sampled screen-space trajectories; it does not yet provide 3D world coordinates, dense optical flow or automatic camera-motion compensation. Cross-shot identity suggestions are provided by the separate re-identification endpoint and require human review. Human review is required.


### Cross-shot character re-identification

After running motion tracking on multiple clips, Hifield saves the highest-confidence representative subject crop for each clip-local track. Existing reports created before representative-crop support must be regenerated by rerunning tracking on those clips. The cross-shot identity endpoint compares those crops with active project character reference profiles using the configured vision model:

- `POST /api/v1/projects/{project_id}/character-reidentification/run`
- `GET /api/v1/projects/{project_id}/motion-tracking/reports` to inspect source tracking reports.

The response groups high-confidence, unique suggestions under `assignments` and ambiguous/unmatched tracks under `needs_review`. A report is saved under `engine/media/reidentification_reports/{project_id}/` and exposed through the local `/media/` mount. The endpoint considers up to 80 track crops from the 30 most recent tracking reports per run. It requires active character profiles, saved tracking reports, local representative crops, and a configured vision provider/API key.

Identity links are suggestions only. The vision model may confuse similar-looking characters or fail on small, occluded, costume-altered or poorly lit crops. Hifield does not automatically rewrite canon or merge track IDs; a human must approve any identity assignment. This is visual continuity assistance, not biometric identification.


### Character Performance Engine

The Character Performance Engine analyzes a local Hifield video with an Ultralytics YOLO pose model (default `yolo11n-pose.pt`). It samples frames, records normalized COCO body keypoints, bounding boxes, joint-angle estimates, torso lean, simple geometric gesture cues and screen-space displacement. Optional vision-model annotations describe directly visible facial configuration (such as mouth open/closed or brows raised); they do not infer emotion, intent or mental state.

Run analysis with `POST /api/v1/projects/{project_id}/character-performance/analyze`, supplying `video_url`, `sample_fps` (0.25–5), `max_frames` (10–600) and `analyze_expressions`. The JSON report is saved under `engine/media/performance_reports/{project_id}/` and served through the local `/media/` mount. Configure the pose checkpoint with `HIFIELD_POSE_MODEL`; the optional Ultralytics/OpenCV dependencies are installed using `pip install -r engine/requirements-tracking.txt`. Model weights may download on first use. Facial cue analysis additionally requires `HIFIELD_API_KEY` and a vision-capable `HIFIELD_VISION_MODEL`.

This is a sampled performance-analysis foundation, not full motion capture. Pose person indices are frame-local (not persistent identities), gesture labels are geometric heuristics, facial cues are descriptive only, and screen-space movement is affected by camera motion. The report also produces ordered performance beats and a shot-continuity direction note that can be used as creative guidance for subsequent shot prompts. This is not yet automated animation retargeting: it does not export a retargetable animation rig, 3D skeleton or motion-capture file. Human review is required.


### Motion Transfer & 2D Animation Retargeting

The Motion Retargeting Engine converts a saved Character Performance report into reusable named-joint 2D animation data. It preserves observed joint directions, applies optional bone-length proportion multipliers, and emits timestamped keyframes with source gesture/joint-angle metadata.

Run `POST /api/v1/projects/{project_id}/motion-retargeting/retarget` with `performance_id` (the 32-character ID from Character Performance analysis), optional `subject_index` (frame-local detected subject index, default 0), and optional `target_proportions`. Supported proportion multipliers are `head`, `upper_arm`, `forearm`, `torso`, `hip_offset`, `thigh`, `shin`, and `face`; each must be between 0.5 and 1.8.

The response includes a `hifield_2d_skeletal_animation_v1` JSON file at `/media/retargeted_animations/{project_id}/{animation_id}.json`. It includes named COCO-17 joints, normalized image coordinates, confidence values, source timestamps, keyframe count, and linear interpolation guidance. The frontend offers a one-click retarget action after a performance analysis.

This milestone is intentionally a 2D retargeting foundation. It does not generate 3D depth, a humanoid rig, FBX/BVH/glTF, game-engine-ready animation, or automatic binding to a particular character mesh. A compatible 2D puppet/rig adapter and human review are required. Person indices can change after occlusion or cuts, and linear interpolation should not cross edit boundaries.


### Character Animation Studio: Preview, Smoothing & Blender Bridge

The Character Animation Studio workspace now previews retargeted 2D skeleton keyframes in the browser. Select a detected subject, generate a retargeted animation, and scrub the sampled keyframes in the interactive skeleton viewer.

Optional moving-average smoothing is supported with windows of 1 (off), 3, or 5 sampled keyframes. Use the default setting for clips containing cuts or fast gestures: the current performance report does not carry a reliable shot-cut map, so smoothing cannot yet protect edit boundaries automatically.

A Blender helper is available at `engine/tools/hifield_blender_import.py`. Download the script and run it from Blender's Scripting workspace or with:

```bash
blender --background --python engine/tools/hifield_blender_import.py -- path/to/animation.json
```

The helper builds a basic 2D armature in the XY plane and inserts sampled rotation keyframes from a Hifield animation JSON file. It is a starter bridge for technical review and further rig work, not a production-ready character rig or universal animation interchange exporter. Review bone orientation, parenting, timing, proportions and deformations in Blender before using the result.

The browser preview is a 2D keyframe viewer. There is not yet a real-time 3D viewport, mesh skinning/weight painting, automatic rig binding, FBX/BVH/glTF export, or Unity/Unreal/Godot adapter. Those require separate rig and engine-specific integrations.


## 3D Character Rigging Engine

- `POST /api/v1/projects/{project_id}/rigging-3d/create` creates and persists a procedural humanoid rest-pose rig manifest.
- The manifest defines a right-handed, Y-up, metre-based coordinate system; named pelvis/spine/head and bilateral limb bones; parent relationships; starter joint limits; character dimensions; and COCO-17-to-rig joint mappings.
- The workspace displays the generated bone hierarchy and links to the manifest JSON and Blender importer at `engine/tools/hifield_blender_rig_import.py`.
- Blender importer usage: `blender --background --python engine/tools/hifield_blender_rig_import.py -- rig_manifest.json`. It creates an armature in rest pose.
- This stage does not create or skin a character mesh, infer depth from 2D footage, solve inverse kinematics, animate fingers/facial controls, or export a production FBX/glTF character. 2D-to-3D motion requires depth estimation and calibration; the current Z coordinates are neutral rest-pose assumptions. The joint limits are starter values, not validated anatomical constraints.


### Procedural Character Mesh & Skinning Blockout
- Character Mesh API creates a low-poly body-blockout manifest from a saved humanoid rig, with one ellipsoid segment per deform bone and a starter facial-control schema.
- Blender helper `engine/tools/hifield_blender_character_import.py` builds an armature plus mesh segments and binds each segment to its matching bone using vertex groups and Armature modifiers.
- This is a rigidly weighted mannequin/blockout workflow, not photorealistic character generation or production smooth skinning. Facial controls are declared but not yet implemented as working shape keys; detailed hands, clothing, hair and eyes are future work.


### Advanced Character Creator (concept-to-canon)
- Project-scoped Character Creator endpoint composes a controlled turnaround prompt and calls the configured Images API adapter.
- Generated concept image is saved under the media library and registered as an active `character` visual identity profile, making it available to Hifield's continuity and cross-shot identity tools.
- Frontend includes character name, description, visual style, costume and palette controls, plus a preview of the generated reference.
- Requires the configured image provider credentials and model. Image generation may produce imperfect view-to-view consistency; review the reference before treating it as final canon.
- Output is a 2D design reference, not a reconstructed 3D mesh. A separate mesh reconstruction, topology, facial geometry and production skinning pipeline is still required.


### 3D Character Reconstruction Blockout (Blender)
- `engine/tools/hifield_blender_character_reconstruct.py` consumes the project mesh manifest and its embedded rig.
- Builds a voxel-remeshed unified body surface from rig-aligned primitives, applies Blender automatic armature weights, adds starter eye/iris/nose/ear/hair geometry, a simple torso costume shell, a jaw-open shape key and per-eye blink shape keys.
- Saves a native `.blend` project and attempts a binary glTF `.glb` export when the Blender glTF exporter is available.
- Run: `blender --background --python engine/tools/hifield_blender_character_reconstruct.py -- path/to/character_mesh_manifest.json output_character.blend`.
- This is procedural stylized reconstruction/blockout, not AI photogrammetry or photorealistic mesh reconstruction. Voxel remeshing can soften detail; automatic weights need inspection; facial controls and costume geometry are starter approximations. Blender runtime and GLB export have not been validated in this repository environment.


### Facial Performance & Dialogue Lip Sync
- `POST /api/v1/projects/{project_id}/facial-animation/generate` creates a project-scoped facial animation JSON timeline from dialogue, requested duration, FPS, expression preset and delivery style.
- The planner emits per-frame simplified viseme channels (jaw open, mouth wide/round/closed, teeth cue), expression channels (smile, brow raise) and blink cues.
- `engine/tools/hifield_blender_facial_animation.py` applies the timeline to matching shape keys in a reconstructed Blender character.
- The character reconstruction script creates starter jaw, mouth-wide, mouth-round, smile and brow shape keys, plus blink keys on eye objects.
- Timing currently uses estimated grapheme allocation and punctuation pauses. It is not speech recognition, phoneme forced alignment, waveform analysis or audio-driven lip sync. For production synchronization, add a forced-aligner or speech model adapter and align the generated voice take before applying the animation.


### Audio-Driven Facial Animation & Word Alignment
- `POST /api/v1/projects/{project_id}/facial-animation/align-audio` accepts a Hifield-generated local voice asset URL, character name, FPS and an artistic expression preset.
- The adapter submits the MP3 to the configured OpenAI-compatible `/audio/transcriptions` endpoint using `whisper-1`, `verbose_json` and word timestamp granularity. It stores the returned word boundaries and builds a per-frame facial animation track.
- The Voice Studio-connected facial performance panel can select an existing generated voice asset and request audio alignment.
- `engine/tools/hifield_blender_facial_animation.py` applies the resulting keyframes to matching shape keys in the reconstructed Blender character.
- Audio-derived word boundaries are not phoneme-level forced alignment. Intra-word mouth shapes are still approximated from word spelling; emotion is selected by the user rather than inferred from vocal prosody. Provider support for word timestamp output is required. Audio must be generated by Hifield and remain available in the engine's local media directory.


### Hifield Character Performance Director
- `POST /api/v1/projects/{project_id}/performance-director/analyze` analyzes a Hifield-generated voice asset and produces a project-scoped acting direction report.
- FFmpeg decodes MP3 to mono 16 kHz PCM. Hifield measures short-window RMS energy and estimates voiced pitch using lightweight autocorrelation. Audio word timestamps and pauses are included in the direction report.
- The director generates per-frame delivery levels, emphasis beats, pause/release cues, restrained head pitch/yaw and gesture-intensity curves. Acting intensity is adjustable in the facial animation workspace.
- The Voice Studio-connected panel exports a report JSON and a Blender importer. `engine/tools/hifield_blender_performance_director.py` applies head and upper-arm curves to available Hifield humanoid bones.
- This is acoustic performance direction, not emotion recognition: energy/pitch do not establish a speaker's psychological state or acting intention. Gesture and gaze controls are procedural suggestions; gaze is currently reported but not applied as eye tracking. Requires FFmpeg, a generated local Hifield MP3 and a transcription provider with word timestamp support.


### Full-Body Acting & Motion Direction
- The Character Performance Director now emits procedural body channels alongside audio-timed head/gaze/gesture cues: spine pitch/sway, pelvis sway/weight shift, clavicle lift, upper-arm swing, elbow bend, wrist turn, knee bend and foot roll.
- Five selectable delivery styles are available: conversational, confident, restrained, emphatic and storytelling. The style and acting-intensity controls shape the amplitude of the generated acting curves.
- `engine/tools/hifield_blender_performance_director.py` maps the channels onto the Hifield 21-bone humanoid rig where matching bones exist. The importer reports missing bones and keeps gaze values in the JSON for future eye-control rigs.
- This is a procedural acting layer driven by measured audio energy, word timing and pause/emphasis events. It is not a learned motion-capture system, biomechanical simulation, foot-contact solver, IK locomotion or automatic emotion recognition. Walking, sitting, turning and character-to-character reaction choreography remain separate action/blocking systems.


### Action & Scene Blocking Engine

The project API now exposes `POST /api/v1/projects/{project_id}/action-blocking/generate`. Supply a character name, FPS (12/24/30), and an ordered list of up to 12 action segments. Supported primitives are idle, walk, run, stop, turn, sit, stand, reach, point and wave. Each segment accepts duration, intensity, turn angle and root-travel distance. Hifield emits a timestamped per-frame root-motion and named-bone rotation track at `/media/action_blocking/{project_id}/{animation_id}.json`.

The Blender bridge is `engine/tools/hifield_blender_action_blocking.py`. Select a compatible Hifield humanoid armature and run `blender --background --python engine/tools/hifield_blender_action_blocking.py -- action_track.json`. It inserts armature-object root motion and matching pose-bone rotation keyframes, and reports which channels were applied.

This is a deterministic procedural blocking foundation, not production locomotion or a physics/IK system. Walking and running use simplified cyclic limb poses and linear root travel; there is no foot locking, terrain adaptation, collision avoidance, balance solver or chair-contact solution. Sit/stand poses are approximations. Local bone axes may need calibration for reconstructed or third-party rigs. Each API request creates one actor track; multi-character staging and interaction choreography require separate actor tracks and manual scene coordination. Blender runtime and visual quality have not been validated in this environment.


### Multi-Character Choreography Engine

The project API exposes `POST /api/v1/projects/{project_id}/choreography/generate`. It accepts two to four named actors, initial stage coordinates and facing directions, per-actor action sequences, timed dialogue cues and a camera shot preset. The result stores synchronized actor tracks, dialogue speaker/listener state, gaze targets, interaction event timestamps and camera-framing hints. Camera presets include two-shot, wide, medium, close-up and over-shoulder; focal length and camera distance are bounded inputs.

The Blender bridge is `engine/tools/hifield_blender_choreography.py`. Select one actor armature and run the importer once per actor, passing the matching name with `--actor "Character Name"`. All actor tracks share the same FPS and timeline origin. Review stage positions, local bone axes, eyelines and timing in the scene.

This milestone coordinates separate actor tracks and dialogue timing, but does not solve collisions, shared IK, hand contact, physically grounded interaction, facial lip-sync, automatic camera movement or live camera projection. Camera output is staging guidance based on initial actor positions, not a rendered camera solution. Actions within each actor track currently play sequentially. Human review and manual scene calibration are required.


### Real-time 3D Director's Stage (initial viewport)
- A Three.js-powered virtual stage is available from the Production navigation.
- Displays procedural humanoid stand-ins, a lit stage floor and grid, camera marker, framing guide, actor labels and a scene-time scrubber.
- Orbit controls support mouse/touch orbit, pan and zoom.
- When a multi-character choreography report is present in the current workspace, actor stage positions and facing direction follow its keyframes as the timeline is scrubbed.
- Install frontend dependencies with `npm install` (Three.js is included), then run `npm run dev`.
- This is an interactive 3D blocking preview, not a final character renderer: actors are procedural stand-ins, animation is currently driven by sparse choreography keyframes, and imported Hifield character meshes, detailed skeletal skinning, IK, collision avoidance, real-time camera animation and rendered lighting are future work.


## Platform foundations (new initial implementation)
- Authenticated account registration/login/current-user endpoints under /api/v1/platform/auth. Passwords use salted scrypt hashes; access tokens are HMAC-signed and expire after 24 hours. Set HIFIELD_AUTH_SECRET to a unique random secret of at least 32 characters. This is a starter auth layer; add verified email, password reset, MFA, refresh-token rotation and managed identity before public launch.
- Unified task-aware provider gateway for text, image, speech and video. HIFIELD_MODEL_ROUTES supports ordered task-specific candidates; HIFIELD_MODEL_FALLBACKS adds OpenAI-compatible fallback model IDs. Text/image/speech route through the OpenAI-compatible contract; video routes between Replicate model slugs. Retries are limited to transient HTTP/network failures, not authentication, validation or malformed-response errors.
- Per-user SQLite usage ledger, configurable internal unit pricing and cost/credit summaries. Costs are estimates unless reconciled with provider invoices; credits are Hifield units, not vendor credits. Existing generation adapters still need usage hooks to meter every live request automatically.
- Scene-to-shot breakdown endpoint creates a structured shot-plan draft. Pipeline assembly endpoint creates a HIFIELD_EDL_V1 edit decision list with sequential video clips and time-aligned voice/music audio tracks. Existing FFmpeg renderer handles transitions, subtitles, audio mixing and MP4 export from valid local media URLs.
- Persistent SQLite background job queue with leases, worker authentication, claim and completion endpoints. This is a queue foundation, not yet a distributed production worker fleet or fully wired generation job executor.
- Optional S3 presigned upload intent endpoint. Configure HIFIELD_S3_BUCKET, AWS_REGION and AWS credentials; bucket policy, encryption, lifecycle, download authorization and malware scanning remain deployment responsibilities.
- Model research/training plan in docs/MODEL_RESEARCH_ROADMAP.md. No proprietary foundation model training is implemented or claimed.
- New platform APIs require Bearer authentication, except worker endpoints which require HIFIELD_WORKER_SECRET. Existing legacy project/generation/render routes have not yet been migrated to per-user authorization; do not expose this development API publicly until that work is complete.
- New platform foundation tests are in engine/tests/test_platform_foundations.py. Execute from engine with python -m unittest discover -s tests. A live integration/build test has not yet been run in this environment.


### Scope and deployment notes for this platform milestone
- Provider fallback now runs across configured candidates within each supported adapter contract: OpenAI-compatible text/image/speech and Replicate video. This is model-level fallback, not arbitrary cross-vendor API translation. Provider health reports local configuration only and does not perform live credential probes or billable test calls.
- Text token usage, image count, speech character count and video duration are recorded as best-effort system-level events from legacy unauthenticated generation routes. Video events use the actual selected routed model. These events are not yet attributed to authenticated users. The usage ledger API can record authenticated per-user usage, but these older routes have not yet been migrated to attach the authenticated user identity.
- The scene-to-shot endpoint currently creates a structured deterministic shot-list draft from scene text; it is not yet an LLM-directed shot-planning workflow. The assembly endpoint returns an EDL; submit that EDL to the existing render endpoint for MP4 export.
- The renderer supports V1 picture clips, A1 audio clips, subtitles, supported transitions, volume and audio fades. It currently renders on the local host and reads only local /media assets.
- Authentication is backend-only at this stage. The existing studio UI does not yet provide signup/login screens, and existing project/generation/render endpoints still need tenant authorization before public deployment.
- SQLite queue primitives provide persistent jobs, leases and authenticated worker claim/completion. Generation tasks are not yet automatically dispatched to a distributed worker fleet; use a separate worker service and configure retries, dead-letter handling and observability before production.
- S3 upload intents are optional and need a configured bucket, AWS credentials, bucket CORS/policy, encryption, retention, download authorization and lifecycle policies.


### Intelligent Production Orchestrator (first integrated planning slice)
- Authenticated endpoint: POST /api/v1/platform/pipeline/orchestrate. It accepts a creative brief, up to 20 scene descriptions, visual style, target runtime, character bible, world bible and explicit continuity facts.
- The text model creates a linked creative direction, scene-by-scene shot plan, time-aware dialogue/sound guidance, editorial sequence and continuity review. Shot prompts include camera, lens intent, lighting, performance, start/end frame descriptions and continuity locks.
- Hifield validates and normalizes shot IDs, durations and assembly references, then creates one persistent orchestrator_shot queue item per shot under the authenticated account. Each job carries a video_generation_request action and the complete shot prompt.
- The configured primary Replicate video model and ordered fallbacks are attached to every shot job. Routing currently follows configured priority order; quality/latency/cost scoring awaits trustworthy per-model benchmark and pricing profiles.
- Response explicitly reports execution_state: queued_not_generated. A separate worker executor still needs to translate these queue items into configured image/video/voice adapters, collect generated assets, synchronize audio, run continuity checks and update the EDL. This endpoint does not generate media or render a film.
- Current project records are not yet tenant-owned, so this endpoint treats project_id as caller-supplied metadata only; it does not read or modify shared project records. The returned creative plan is returned to the caller and is not yet persisted as a project workspace document.
- Text model availability and provider charges apply. The plan is a model-generated draft and needs creative approval before production.


### Autonomous Production Worker
- Run from the `engine/` directory with `python -m app.worker`. The dedicated worker claims `orchestrator_shot` and `orchestrator_repair` jobs; the generic worker-claim endpoint excludes the autonomous shot/repair job kinds.
- Each job submits its shot prompt to the configured Replicate video adapter, checkpoints the provider's local job ID, polls for completion, downloads the MP4 and saves the local media URL and provider metadata in the authenticated job result.
- Heartbeats extend the SQLite lease. Failed attempts are requeued up to `HIFIELD_WORKER_MAX_ATTEMPTS`; terminal failures become `failed`. Worker restarts resume a checkpointed provider prediction instead of submitting a duplicate generation.
- Monitor account-scoped queue counts at `GET /api/v1/platform/workers/queue`; inspect individual output at `GET /api/v1/platform/jobs/{job_id}`.
- Configure worker polling, lease duration, retry limit, timeout, idle delay and log level with the `HIFIELD_WORKER_*` variables in `engine/.env.example`.
- The autonomous worker executes original video-shot jobs and queued Kling Omni repair jobs. Dialogue can be generated separately from explicitly supplied text through the authenticated plan dialogue endpoint; plan-aware EDL assembly and FFmpeg render submission are connected through the assembly endpoint. Automatic continuity review, S3 asset upload and a fully unattended dialogue-to-picture synchronization pass remain separate. Original video-shot requests are capped at 15 seconds; repair jobs edit an extracted segment of up to 8 seconds and merge it back into the original full-duration shot. Run API and worker on the same host with the same SQLite database and generated-media directory; distributed multi-host operation needs shared storage and a distributed queue.


### Automatic Film Assembly (plan-to-render)
- The autonomous shot worker now carries the production plan's editorial sequence into each shot job, so the final assembler can restore the intended shot order and transitions.
- Authenticated readiness endpoint: `GET /api/v1/platform/pipeline/plans/{plan_id}/readiness`. It reports expected/completed/missing/failed shots, queue states and ordered shot IDs.
- Authenticated assembly endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/assemble`. It builds a `HIFIELD_EDL_V1` from completed shot results, optionally adds supplied dialogue/music files on A1 with start times, volume and fades, then queues the existing FFmpeg renderer.
- Request fields: `title`, optional `voice_assets` and `music_assets` arrays (each must reference a local `/media/` URL and may include `start`, `duration`, `volume`, `fade_in`, `fade_out`), output `width`/`height`/`fps`, and `render` (default true). Supported profiles are 720p/1080p at 24/25/30 fps.
- Assembly is account-scoped and refuses to proceed while any expected shot is not successfully generated. It follows the model-authored assembly sequence, falling back to shot-plan order only if an entry is absent.
- The response returns the EDL plus render job ID/status endpoint. Poll the account-scoped `GET /api/v1/platform/pipeline/renders/{render_job_id}` endpoint for completion; successful output is available at the returned `output_url`.
- Audio is never fabricated: saved dialogue generated through the plan dialogue endpoint and supplied local music assets are included only when available. The assembly engine does not extract final dialogue from the planner's dialogue-sync notes or generate music automatically. It does not automatically run the continuity supervisor or grant final-release approval; keep those as review gates.
- Tests for ordering, readiness, missing-shot blocking, audio timing and local-media validation are in `engine/tests/test_film_assembly.py`. Execute from `engine/` with `python -m unittest discover -s tests`.


#### Dialogue generation for an assembled plan
- Authenticated endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue`. Supply explicit dialogue lines with text, character label, voice, delivery instructions, start time and optional duration. Hifield calls the configured speech adapter and stores the resulting MP3 asset against the plan and authenticated account.
- Retrieve saved takes with `GET /api/v1/platform/pipeline/plans/{plan_id}/audio-assets`. The plan-aware assembly endpoint automatically places saved dialogue on A1; additional approved voice/music assets can also be passed in the assembly request.
- Speech usage is attributed to the authenticated account. Dialogue timing uses ffprobe's measured MP3 duration when available, otherwise a word-count estimate, unless the caller supplies duration/start; it must still be reviewed against picture and lip-sync. The production planner does not invent dialogue, and this endpoint only speaks text explicitly supplied by the user.
- Existing local music assets can be stored per plan with `POST /api/v1/platform/pipeline/plans/{plan_id}/music-assets`; saved music is automatically added to the final EDL and reflected in readiness. The Film Pipeline UI includes a save action. Hifield does not yet synthesize original music or sound effects.
- Music generation is not yet implemented as an audio-generation adapter. Existing sound design planning can guide music/SFX work, but actual music files must be generated externally and supplied as local `/media/` assets.

- Film render jobs are associated with the authenticated account in the platform queue. Use the authenticated platform render-status endpoint rather than exposing the legacy unauthenticated render status route in a multi-user client.

- The Production Control Center now includes a Film Pipeline tab for plan readiness, dialogue generation, music-asset attachment, assembly submission and authenticated render-status polling.

- The Film Pipeline tab can also submit a new scene brief directly to the orchestrator and display the returned plan ID, so the normal workflow does not require a manual API call to create a plan.


## Generative music and sound effects

Hifield's Film Pipeline Console can generate plan-scoped original audio:
- **Music:** Stability AI Stable Audio 3.0 text-to-audio, instrumental prompt mode, asynchronous provider polling and local media persistence.
- **Sound effects / Foley:** ElevenLabs Sound Effects v3, with duration and loop controls.
- Generated MP3/WAV assets are measured with FFprobe when available, usage-metered, saved to the production plan, previewable in the UI, and passed into the film EDL audio track at their configured start/volume/fades.
- Configure `HIFIELD_STABILITY_API_KEY` and/or `HIFIELD_ELEVENLABS_API_KEY` in the engine environment. Keep credentials server-side. Music requests are limited to 1–180 seconds in this initial UI; SFX to 0.5–30 seconds.
- The Stability generation endpoint is asynchronous and the current HTTP route polls synchronously with a configurable timeout. For production-scale concurrency, move this work to the durable job queue and expose job status instead of holding an API request open.
- The adapters are provider integrations, not proprietary Hifield audio foundation models. Live generation requires valid provider credentials and was not exercised by CI.


## Intelligent Audio Director

The Film Pipeline Console includes an AI soundtrack director. It reads the ordered shot plan (scene, action, dialogue-sync notes and existing shot audio cues) and returns a validated cue sheet for instrumental score, Foley, sound effects, ambience and transitions. Cue start positions are converted from shot-relative offsets to the assembled film timeline. Each cue includes a provider-ready prompt, duration, mix role, level, fades, loop suggestion and dialogue-ducking recommendation.

- `POST /api/v1/platform/pipeline/plans/{plan_id}/audio-direction` creates and stores a plan-specific cue sheet.
- `GET /api/v1/platform/pipeline/plans/{plan_id}/audio-direction` retrieves the last saved direction.
- In the UI, select **Use this cue** to load its prompt, duration and timeline position into the music/SFX generator. Generation remains an explicit user action to avoid unexpected provider charges.
- Music and SFX roles are preserved as EDL metadata; both are placed on the current audio track with individual start, volume and fade settings.

Current scope: the director plans cues and recommends dialogue ducking; it does not yet perform automatic sidechain ducking, loudness normalization, stem separation, spatial panning or automatic multi-track mixing. Review the cue sheet and final render. Live model and audio-provider calls require configured credentials and were not validated by CI.

## Automatic Visual Repair Intelligence

The Film Pipeline Console can convert the latest plan-level visual quality review into saved, shot-specific repair briefs:
- POST /api/v1/platform/pipeline/plans/{plan_id}/repair-tasks creates briefs from technical critical/warning findings and semantic warning findings; GET /api/v1/platform/pipeline/plans/{plan_id}/repair-tasks retrieves them.
- Each brief identifies the source shot and media, target timestamp/window, finding and recommended correction, canonical identity references, neighboring shot context, and a constrained repair prompt designed to preserve unaffected composition, camera, performance, lighting and scene details.
- Semantic frame indices are mapped to the representative 20/50/80-percent positions. Shot-wide technical findings use the midpoint unless a timestamp is available.
- The endpoint verifies that the source media manifest still matches the reviewed assets before preparing tasks. Results are account-scoped and persisted.
- Explicit generation: POST /api/v1/platform/pipeline/plans/{plan_id}/repair-tasks/{task_id}/submit queues a Kling Omni repair job. The autonomous worker handles the job, checkpoints the provider prediction for restart recovery, downloads the result, and merges the generated segment into the original shot while preserving the original shot audio and overall duration. Configure HIFIELD_VIDEO_API_KEY, HIFIELD_PUBLIC_BASE_URL (public HTTPS), FFmpeg and ffprobe; generation may incur provider charges.
- Replacement review: POST .../{task_id}/evaluate screens the merged full-shot replacement around the repaired timestamp against active canonical identity references and the actual preceding/following shot boundary frames when those shots exist. POST .../{task_id}/approve requires a human note and explicit acknowledgement of flagged/uncertain results. Only then is the source shot job updated to use the replacement. The original URL is retained in the job result and repair task.
- After an approved replacement, all prior continuity and quality approvals are invalidated. Fresh reviews are required, and assembly verifies that both approved reports match the current source-media manifest. The generated replacement segment is retained separately for audit.
- Tests: engine/tests/test_repair_intelligence.py. Run from engine/ with python -m unittest discover -s tests.

## Film-Level Director & Editorial Refinement

The Film Pipeline Console now includes a plan-level director pass before export:
- `POST /api/v1/platform/pipeline/plans/{plan_id}/director-review` builds an ordered cut report from completed shot metadata and the latest available picture-quality and continuity findings.
- It checks heuristic pacing outliers, repeated adjacent framing, scene-boundary hard cuts, dialogue-sync cues without attached voice assets, missing soundtrack assets, and carries forward critical/warning findings from existing QA reports.
- The report includes runtime, shot sequence, prioritized P0/P1/P2 revision actions and per-shot recommendations. `GET .../director-review` retrieves the latest report.
- `POST .../director-review/approve` requires a human review note. Approval is tied to the exact shot/media source manifest; any source change requires a fresh director review.
- Final plan assembly/export is now blocked until the latest director review is approved as well as the existing continuity and visual-quality release gates.
- The pass is advisory: it does not trim, reorder, regenerate, regrade or replace footage. Apply revisions in the editor, then rerun affected quality/continuity/director reviews.

Limitations: the first implementation is a deterministic editorial supervisor using shot-plan metadata and existing QA reports. It does not yet watch the complete assembled MP4 continuously, perform semantic narrative comprehension, estimate audience emotion, or optimize pacing from learned audience-response data. Heuristic warnings are suggestions, not automatic editorial decisions.

## Director's Cut Workbench

After the director review, visual-quality review and continuity review are all approved against the current shot-media manifest, Hifield can create three separate editable EDL versions:
- **Original Cut** — exact unchanged assembly.
- **Tight Pacing Cut** — reduces only shots flagged as potentially overlong by 20%, with a 1.5-second minimum. It records explicit trim-out changes and reflows picture timing.
- **Cinematic Transition Cut** — adds restrained cross-dissolves at scene boundaries that were otherwise hard cuts.

API:
- `POST /api/v1/platform/pipeline/plans/{plan_id}/director-cuts` creates and persists the alternatives.
- `GET /api/v1/platform/pipeline/plans/{plan_id}/director-cuts` lists saved versions and marks versions stale when source shots change.
- `POST /api/v1/platform/pipeline/plans/{plan_id}/director-cuts/{version_id}/render` queues an FFmpeg preview render for a saved version.
- Render status is available from the returned `render_status_endpoint`.

The original master EDL and generated shots are never overwritten. Alternative cuts are stored as separate EDL JSON documents. All variants require current director, continuity and visual-quality approvals before preview rendering.

Limitations: these are deterministic editorial alternatives, not a learned automatic editor. The tight cut trims flagged shot tails and does not detect exact action beats or dialogue syllable boundaries. Audio cue start positions are shifted by the cumulative picture trims before each cue; review dialogue/music sync after shortened picture edits because the first pass does not align to exact spoken phonemes or action beats. The cinematic transition option uses a fixed 0.5-second FFmpeg dissolve at scene boundaries. Human editorial approval remains essential.


### Intelligent Script-to-Film Verification
- Authenticated plan endpoints: `POST/GET /api/v1/platform/pipeline/plans/{plan_id}/script-verification`. Requires completed shots plus current director and five-frame cinematic reviews; reports are stored per account and plan and marked stale when source media changes.
- Submit the original screenplay text and a JSON array of scene requirements. Each scene item supports `scene_id`, `description`, `required_actions`, `required_characters`, `character_intentions`, `expected_dialogue`, and optional `shot_requirements` entries keyed by `shot_id` for precise per-shot overrides.
- The vision model compares existing chronological sampled frames with the screenplay/scene/shot requirements. It reports action support or gaps, required-character visibility, intention alignment, possible story deviations, uncertainty and targeted replacement-shot directions.
- When expected dialogue exists (from timed saved dialogue assets or shot-scoped script requirements), Hifield transcribes the saved generated dialogue MP3 when available, or extracts audio from the relevant video shot when no dialogue asset is attached. The configured OpenAI-compatible transcription endpoint compares recognized words with expected text. Temporary extracted MP3 files are removed after transcription. If audio or transcription is unavailable, dialogue is marked unverified; generated text is not treated as proof of spoken dialogue.
- Findings are advisory and require human review. No footage, screenplay, EDL, character canon or approved cut is modified. Replacement directions are briefs only and must be explicitly reviewed and submitted through the existing repair workflow.
- Limitations: visual evidence is sparse and may miss actions/characters between samples; intention alignment is interpretive; ASR can mishear words and does not verify speaker identity; scene-level requirements may be broad, so use `shot_requirements` for shot-specific actions/dialogue. Vision and transcription provider charges may apply. Requires FFmpeg/ffprobe, a vision-capable configured model and transcription endpoint support.


### Automatic Screenplay-to-Production Repair Director
- Authenticated endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/script-repair-tasks`. It converts the latest current screenplay verification's targeted visual findings into the existing shot-repair task format, preserving source shot IDs, target time windows, canonical identity references and neighboring-shot context.
- Requires the latest script-verification report and visual quality review to match the current source-media manifest, plus at least one active saved canonical character or prop reference. Repeating the request for the same verification is idempotent and returns its existing tasks rather than duplicating them.
- Replacement briefs incorporate missing/partial required actions, required character coverage, character-intention deviations and possible story deviations where the vision model supplied a concrete replacement direction. Tasks are saved into the same repair queue and appear in the existing repair workbench.
- Each task still requires a separate explicit user action to submit paid Kling Omni generation. The autonomous worker creates a replacement segment; Hifield then evaluates identity and neighboring-shot boundaries. Human approval is mandatory before the source shot job is updated. Original source media is retained and fresh continuity/quality reviews are required after replacement.
- Dialogue-only deviations are deliberately excluded from video repair tasks because the current Kling replacement path preserves original audio. They remain listed in the API response for a future dialogue/audio replacement workflow.
- No provider call or generation credits are used when converting findings into repair briefs. Repeated conversion for one verification does not create duplicate tasks.
- Limitations: this stage creates targeted repair briefs, not a fully automatic multi-shot reshoot plan; it depends on the visual verification's model-generated direction and sparse sampled frames. It does not guarantee a successful correction, regenerate dialogue audio, or automatically install a replacement.


### Dialogue & Performance Correction Engine
- Authenticated endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections`. It generates a new speech take using the configured OpenAI-compatible speech route, with explicit character, voice, corrected text, emotional intention, delivery preset and additional performance direction.
- Optional `replaces_asset_id` targets an existing active dialogue take. The new MP3 is stored separately as `dialogue_candidate`; the active take and original timeline remain unchanged until approval.
- Hifield attempts transcription with word timestamps and builds a facial-animation JSON track at 24 fps. Word boundaries are audio-derived; intra-word viseme shapes are approximated from spelling. Emotion and delivery influence expression/articulation intensity but are user-directed presets, not inferred emotion.
- API: `GET /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/lip-sync` returns the full `hifield_audio_aligned_facial_animation_v1` JSON track when alignment succeeds.
- API: `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/approve` requires an 8–1000 character human approval note. If automatic lip-sync alignment was unavailable, explicit `acknowledge_unsynced=true` is also required. On approval, the prior take is retained as `dialogue_backup` and the candidate becomes the active `dialogue` asset.
- The Production Control Center provides active-take selection, corrected script entry, emotion/delivery controls, voice preview, alignment summary, timed-word inspection and approval. Reassemble the film after approval to use the replacement take.
- Blender importer `engine/tools/hifield_blender_facial_animation.py` now accepts both the estimated text-timed and audio-aligned facial animation formats, and applies matching shape-key channels where present.
- Requirements: configured speech provider/API key; for lip-sync, a compatible transcription endpoint that supports verbose JSON word timestamps and local FFmpeg/ffprobe-generated MP3 assets. Speech and transcription provider usage may incur charges.
- Limitations: this is voice re-synthesis using a selected provider voice, not voice cloning or guaranteed actor-voice identity transfer. The system does not automatically infer the right emotion, preserve exact acoustic identity, perform phoneme-level forced alignment, or verify the resulting acting against the original video. Facial animation requires compatible shape keys in the character mesh; Blender playback was not validated in a live render. Human listening, timing review and approval remain required.


### Unified Audio-Driven Character Acting Engine
- Authenticated endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting`. Creates a unified acting track for an account-owned active or pending dialogue take. One transcription result is shared across facial and full-body performance analysis.
- Combines audio-timed word boundaries and estimated visemes with PCM vocal energy, rough autocorrelation pitch, head accents, gaze direction, phrase pauses, gesture intensity, spine/pelvis motion, clavicle, arm, elbow, wrist, hip, knee and foot channels.
- Emotional intention and vocal delivery default to the selected dialogue take. Delivery maps to a procedural performance style and acting intensity; FPS, style and intensity can be overridden within bounded values.
- `GET /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting` returns the complete `hifield_audio_driven_acting_v1` JSON track. Reports are account/plan scoped and persisted in `plan_dialogue_acting`.
- Production Console provides Generate full audio-driven acting and Load full acting timeline actions, with keyframe, word, vocal feature and channel summaries.
- Blender importer: `engine/tools/hifield_blender_audio_acting.py`. Select the target Hifield humanoid armature and run Blender with the generated JSON after `--`. It applies body/head/gaze pose-bone curves and facial shape-key curves where compatible controls exist, and reports missing controls.
- Requires the configured word-timestamp transcription provider, local generated MP3, FFmpeg/ffprobe and a compatible Hifield Blender rig. Provider and compute usage may incur costs.
- Limitations: visemes inside each timed word remain spelling-based estimates; vocal energy/pitch are not emotion detection; acting curves are procedural suggestions, not learned motion capture or physically simulated motion. Eye control depends on compatible eye bones; face control depends on shape keys. Live Blender rendering has not been validated in CI.


### Digital Actor — Phoneme-Aware Facial Performance & Rig Diagnostics
- Unified audio-driven acting now builds a phoneme-aware articulation timeline from the shared ASR word timestamps. It uses eSpeak NG/eSpeak IPA when installed, with a lightweight grapheme-to-phone fallback. Phone visemes drive jaw, lip width, rounding, closure and teeth-show channels in the final facial/body keyframes.
- API: the existing `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting` now returns `phoneme_count` and `phoneme_method` in its summary. The GET acting endpoint includes the complete `phoneme_timeline` and per-frame `phoneme`/viseme channels.
- The Blender audio-acting importer now animates the starter character's iris objects for visible horizontal/vertical gaze, applies face shape keys, and reports missing bones, shape keys and iris objects. The procedural character reconstruction script now supplies a Teeth_Show facial shape key.
- Blender rig diagnostics: `engine/tools/hifield_blender_rig_diagnostics.py`. Run with the character armature selected; it checks named body bones, facial shape keys and eye/iris objects, and can write a JSON compatibility report. Compatibility is not a production-readiness certification.
- The system still uses estimated phone timing distributed inside ASR word spans. eSpeak supplies a phone sequence, not acoustic forced alignment. A specialist forced aligner, dialect-aware pronunciation, coarticulation, emotion inference and production-grade facial topology are not included.
- The generated character remains a stylized blockout. Facial controls are starter shape keys; iris translation is a simple gaze proxy. Blender scripts require a compatible character scene and need manual animator inspection. Live Blender rendering is not covered by CI.

## Neural Character Reconstruction — Reference-Guided Briefing (Phase 1)
- Authenticated `POST /api/v1/platform/characters/reconstruction/brief` validates 1–12 reference images, records view labels (front, side, three-quarter, back, close-up and full-body), estimates view coverage, identifies missing recommended angles and preserves supplied identity-profile traits as reconstruction locks.
- The brief defines target deliverables (rigged GLB, Blender project or static GLB), UV/PBR/material requirements, humanoid rig and facial-control requirements, plus quality gates for identity, multi-view consistency, topology, materials and deformation.
- `GET /api/v1/platform/characters/reconstruction/briefs` lists the signed-in user's latest 50 briefs. Briefs are account-scoped in SQLite.
- Current implementation is **planning and reference validation only**. It does not generate neural geometry, textures, production skinning or a 3D asset. No compatible external 3D-generation adapter is configured in this phase. The existing Blender procedural character tool remains a stylized blockout and is not upgraded into a neural model by this endpoint.
- Use HTTPS or local `/media/` reference URLs. A sparse or single-view reference set is explicitly marked low confidence and prompts for additional views. Human review remains required.

## Neural 3D Generation Adapter — Meshy API v2
- First provider-backed 3D generation adapter: `engine/app/meshy_adapter.py`, using Meshy's current API v2 asynchronous Image-to-3D endpoint and shared task-status endpoint.
- Configure `HIFIELD_MESHY_API_KEY`, `HIFIELD_MESHY_MODEL` (default `meshy-t3-preview`) and `HIFIELD_MESHY_TEXTURE_MODEL` (default `meshy-7`). The selected preset requests a quad-dominant mesh, A-pose, textured PBR output, GLB + FBX, and optional multi-view preview thumbnails.
- Authenticated API: `POST /api/v1/platform/characters/reconstruction/briefs/{brief_id}/generate` submits a billable provider task; `GET /api/v1/platform/characters/reconstruction/generations/{generation_id}` refreshes status and downloads the GLB into the user's Hifield media folder after success. Generation records are account-scoped.
- The 3D Character Lab UI is available in the production navigation. Sign in through Production Control Center first. Meshy requires an API key and available provider credits. For local `/media/` references, set `HIFIELD_PUBLIC_BASE_URL` to a publicly reachable HTTPS origin so Meshy can fetch the image. Remote references must also be HTTPS.
- Provider output URLs are signed and expire; Hifield validates the Meshy asset host, downloads the GLB (maximum 250 MB), validates the GLB signature and stores a local copy. Usage records include provider-reported consumed credits when supplied.
- The latest workflow now submits up to four labeled views to the Multi-Image to 3D endpoint when at least two references are provided; single-view briefs use Image-to-3D. Meshy generation does not itself guarantee production-ready topology, a humanoid rig, facial blendshapes, identity match, animation-ready skin weights or character likeness. Hifield's next steps are provider multi-image fusion where supported, automated mesh/rig diagnostics, Meshy rigging integration, and Blender import/retarget validation.
- No live Meshy task was submitted during development; credentials and paid provider credits are required to test an actual model.


## Neural Multi-View Character Reconstruction & Automatic Rigging

The 3D Character Lab now supports a staged Meshy API v2 character workflow:

- Add one to four labeled views (front, left, right, back). When at least two views are supplied, Hifield sends up to four to Meshy's **Multi-Image to 3D** endpoint, with the front view first. A single reference uses the Image-to-3D endpoint. Multi-image requests use supported Meshy 7.x geometry models, PBR texturing, a remesh target of approximately 30,000 polygons, and GLB/FBX outputs.
- Multi-view reconstruction is not available with Smart Topology models. Hifield rejects unsupported model selections rather than silently dropping reference images. Meshy requires publicly reachable HTTPS image URLs; local media references are converted through `HIFIELD_PUBLIC_BASE_URL`.
- After the mesh task succeeds and Hifield has saved the original GLB, the user can explicitly submit a separate humanoid **Rigging API** task. The default skeleton is Mixamo; available templates include Blender Rigify Basic Human, Unity Humanoid, Unreal Engine 5 Mannequin and others. The rig task can also return walking and running GLB animation previews.
- Authenticated routes:
  - `POST /api/v1/platform/characters/reconstruction/briefs/{brief_id}/generate` submits the single- or multi-view mesh generation.
  - `GET /api/v1/platform/characters/reconstruction/generations/{generation_id}` refreshes mesh status and saves the original GLB.
  - `POST /api/v1/platform/characters/reconstruction/generations/{generation_id}/rig` submits a separate paid rigging task after successful mesh generation.
  - `GET /api/v1/platform/characters/reconstruction/riggings/{rigging_id}` refreshes rig status and saves the rigged GLB plus available walking/running GLB previews.
- Mesh and rig tasks are account-scoped and persisted separately. The original unrigged GLB is never overwritten. Provider-reported credits are recorded separately for mesh and rigging tasks.
- Provider calls are never automatic on status refresh. Mesh generation and rigging each require an explicit user action, and each may consume Meshy credits.

Limitations: Multi-view fusion quality depends on consistent images of the same character and supported view angles. Meshy may reject non-humanoid or incorrectly posed models during rigging; its rigging docs recommend a clear A/T pose, correct +Z facing and a mesh below 380,000 triangles. A successful skeleton does not guarantee clean deformation, correct hands, facial blendshapes, lip-sync controls or a production-ready Hifield rig. Hifield currently stores the provider rig and sample locomotion clips but does not yet run automated deformation/retarget validation in Blender. No live Meshy generation or rigging task was submitted during CI; credentials and paid provider credits are required for an end-to-end provider test.


### Interactive 3D Character Preview & Motion Playback
- The 3D Character Lab now loads saved original or rigged GLB assets into an interactive Three.js viewport with orbit, zoom, cinematic preview lighting and a ground grid.
- When the Meshy rig task returns walking/running GLB assets, the user can switch the viewport between the original mesh, rigged character, walk cycle and run cycle. Embedded animation clips play in the viewer and can be paused without restarting the scene.
- The preview is client-side and does not alter the source GLB, skin weights, rig or animation data. It is a review viewport, not a Blender-equivalent authoring tool or a guarantee of deformation quality. Browser WebGL support and access to the Hifield media URL are required.


## Digital Actor — Rig Compatibility & Choreography Retargeting
- The 3D Character Lab can inspect a saved rigged GLB's glTF 2.0 JSON chunk, enumerate skinned joints, detect embedded animation clips and map common Mixamo/provider bone names to Hifield semantic controls.
- The compatibility report lists required torso, arm and leg joints, missing channels, joint coverage and the resulting semantic-to-provider bone map. A complete name map is a structural prerequisite—not a guarantee of correct rest-pose axes, skin weights or deformation.
- Authenticated endpoints:
  - `POST /api/v1/platform/characters/reconstruction/riggings/{rigging_id}/compatibility` inspects the account-owned rigged GLB.
  - `POST /api/v1/platform/characters/reconstruction/riggings/{rigging_id}/retarget` accepts a Hifield `hifield_multi_character_choreography_v1` document and a character name, then maps one actor track to the provider's actual bone names. The output JSON is saved to the user's character media directory.
- The Character Lab UI exposes skeleton inspection, coverage, mapping details, choreography JSON input and a retarget JSON download.
- Blender importer: `engine/tools/hifield_blender_retarget_glb.py`. Run Blender in background with the rigged source GLB and downloaded retarget JSON; it imports the GLB, inserts root and bone animation, saves a working `.blend` and exports an animated GLB. The original rigged asset is never overwritten.
- Retargeting currently transfers Hifield Euler channels by semantic name and converts Y-up coordinates to Blender Z-up.
- Optional Blender deformation check: `engine/tools/hifield_blender_rig_validation.py`. Run with the rigged GLB and optional retarget JSON; it reports armature-bound meshes, weighted/unweighted vertices, unused deform bones and small upper-arm/thigh/head rotation probes. It writes a JSON diagnostic without saving or changing the source GLB. A probe that moves vertices only proves that a skinning path responds; visual deformation still requires an animator's inspection.
 It does not solve rest-pose differences, bone roll, IK, foot locking, contact, collision or corrective facial animation. Missing semantic bones are reported and skipped. Review the resulting motion and deformation in Blender before using it in a final render.
- This milestone does not yet auto-attach imported GLBs to the Three.js Stage or automatically bind audio-driven facial shape keys. The same semantic rig map is the foundation for that next integration.


### Live Digital Actor Stage Integration
- The main 3D Stage can now receive a rigged character GLB from the 3D Character Lab. Selecting/refreshing a successful rigged asset publishes it to the shared Stage workspace; the actual GLB replaces the matching procedural stand-in while other actors retain their stand-ins.
- The Stage loads GLB via Three.js GLTFLoader, fits it to the stage, reports loaded skeleton bone and morph-target counts, and retains the original Character Lab preview and source GLB unchanged.
- Retargeted Hifield choreography JSON can be passed from Character Lab into the Stage. The scrubber applies sampled root translation/rotation and provider-named bone Euler keyframes to the loaded skeleton. Existing scene choreography continues to drive actor stage position, facing and speaking state.
- The Stage accepts the existing audio-aligned facial animation payload and maps supported jaw, mouth width/rounding/closure and smile/frown channels to matching GLB morph targets when those controls exist. Missing provider morph targets are not fabricated.
- Runtime diagnostics report model load status, bone/morph counts, retarget connection and facial-track connection. GLB load failure leaves the procedural actor visible.
- Limitations: retarget keyframes are applied by bone name and Euler values without rest-pose solving, IK, foot locking or interpolation between sparse keys. Facial aliases are best-effort and depend on the provider GLB's morph-target names. The shared Stage currently loads one rigged actor at a time; other choreography actors remain procedural. Browser WebGL/real GLB playback and Blender deformation validation must be checked on a configured deployment; CI only verifies frontend build and backend tests.


### Multi-Character Digital Actor Performance & Camera Director
- The shared Stage now supports a collection of rigged character assets. Character Lab publishes assets by character name; each choreography actor loads its matching GLB, while unmatched actors retain the procedural stand-in.
- Each actor independently receives its saved retarget track and optional facial animation track. Body root/bone keyframes and compatible facial morph channels are evaluated against the same scene scrubber.
- Added synchronized play/pause/reset playback and a director camera selector: auto-frame, wide master, two-shot, medium, close-up and over-the-shoulder. Camera target and distance respond to actor stage positions as the scene is scrubbed; the camera marker follows the virtual camera.
- Per-actor diagnostics show GLB loading/failure, skeleton bone count and morph-target count. A failed asset does not remove its stand-in.
- Limitations: camera presets are framing templates rather than editable camera keyframe tracks, lens choreography, focus pulling or collision-aware camera planning. Retargeting remains name/Euler-based without IK, rest-pose solving or foot locking. Facial animation requires matching morph targets. Actual multi-asset browser playback and provider-generated character combinations need validation in a configured browser session.


## Professional Character Interaction & Motion Engine

- New solver: `engine/app/interaction_engine.py`. It accepts an existing `hifield_multi_character_choreography_v1` track and produces a separate `hifield_interaction_solve_v1` report; the source choreography is never overwritten.
- Collision-aware stage blocking: synchronized actor tracks are checked against a configurable minimum stage-footprint separation. A deterministic symmetric correction pushes actors apart, with unresolved boundary cases reported as warnings.
- Hand-to-prop / hand-to-point contact: supports `hand_contact` events for left or right hands. An analytic two-bone arm solver estimates shoulder, elbow and wrist world-space targets and reports reach residuals for unreachable targets.
- Foot planting: `foot_lock` events preserve a stage-space foot anchor over a time interval by adjusting the actor root track. This is a simplified constraint, not a terrain-aware gait solver.
- Static props: up to 40 named props can be placed as contact targets. Up to 100 events and 5,000 source/output keyframes are accepted per solve.
- API: `POST /api/v1/projects/{project_id}/interaction/solve`. The body contains `choreography`, optional `props`, optional `events`, and `minimum_actor_separation`. The JSON report is saved under `/media/interaction_solves/{project_id}/`.
- The 3D Stage now has an Interaction Workbench with a sample briefcase handoff, editable JSON for props/events, collision separation control, solve diagnostics and a download link. Solved actor positions drive the Stage preview; elbow, wrist and planted-foot targets appear as markers.
- Event examples:
  - `{"type":"hand_contact","actor":"Character A","hand":"right","start_seconds":0.5,"end_seconds":2.5,"prop_id":"briefcase"}`
  - `{"type":"foot_lock","actor":"Character B","foot":"left","start_seconds":0,"end_seconds":1.5}`
- Tests: `engine/tests/test_interaction_engine.py` covers two-bone reach, unreachable targets, collision correction, prop contact, foot locking, validation and keyframe limits.

Limitations: actor avoidance is a 2D stage-footprint approximation, not full-body collision detection or physics. Hand targets are calculated in world space but are not yet converted to provider-specific bone rotations or applied as mesh deformation in the live Stage. Foot locks do not solve ankle orientation, balance or uneven terrain. Props do not have grasp/release dynamics. Human review is required before production use.


## Advanced Camera Path & Cinematography Engine

- New planner: `engine/app/camera_director.py`. It generates a separate `hifield_camera_path_v1` document from the current project choreography and initial actor staging.
- Supported deterministic camera moves: dolly in/out, truck left/right, crane up/down, orbit, tracking and push/pull. Each generated path contains three time-ordered keyframes with camera world position, look target and field of view.
- Lens control: start/end field-of-view values are bounded to 18–90 degrees and converted into approximate 35mm-equivalent focal-length metadata. Focus distance is stored as advisory metadata.
- Authenticated-by-project-existence API pattern used by current project routes: `POST /api/v1/projects/{project_id}/camera-path/solve`. Send `choreography`, `movement`, `duration_seconds`, `start_fov`, `end_fov` and `focus_distance`. The report is saved under `/media/camera_paths/{project_id}/`.
- The 3D Stage consumes the path on the scene timeline and smoothly interpolates camera position, look target and FOV. The camera marker follows the animated camera. Existing manual camera presets remain available.
- Manual camera blocking: pause/scrub the Stage, orbit/pan/zoom to a desired view and press **Capture camera keyframe**. Capture at additional timeline positions to create a preview-only manual path; use **Clear manual path** to return to preset framing. Generated paths can be downloaded as JSON.
- The Stage workbench exposes movement type, duration, start/end FOV and focus distance, with a generated path preview and downloadable JSON.
- Tests: `engine/tests/test_camera_director.py` covers all movement types, timing, lens metadata, vector/time validation and invalid requests.

Limitations: paths are deterministic blocking templates based on initial actor positions, not semantic AI cinematography. Interpolation is smoothstep between position/target/FOV keys. Focus distance is metadata only: no depth-of-field renderer or focus pulling is active. No camera collision avoidance, subject occlusion analysis, lens distortion, physical camera rig, motion blur or cinematic path optimization is implemented. Review camera framing in the Stage before production use.


## Advanced Camera Path & Cinematography — trajectory follow-up
- Camera paths now sample the choreography's interpolated actor positions at the beginning, midpoint and end of the move. The look target follows the cast rather than remaining fixed at the initial stage center.
- Path validation requires ordered keyframes spanning the full duration, supported frame rates (12/24/30/60), finite bounded camera vectors, non-degenerate camera-to-target distance and bounded focus metadata.
- Manually captured Stage camera paths can be saved to the active project's media library through the camera-path endpoint. Capture the first keyframe at 0 seconds and the final keyframe at the full scene duration before saving.
- Remaining limitations: only three generated blocking samples are produced; camera collision/occlusion, depth-of-field, lens breathing, focus pulling and physical camera constraints are not simulated. Manual keyframes are previewed in the browser and saved as JSON, not baked into a native 3D camera rig.

## Advanced Facial Acting & Emotion Performance Engine
- Dialogue acting now accepts up to 40 director-authored emotion/gaze beats with start/end seconds, an emotion label, intensity and normalized gaze direction. Supported labels: neutral, happy, sad, angry, fearful, surprised, disgusted and contempt.
- Produces a time-varying facial expression track with softened beat boundaries, brows, cheeks, eye aperture/squint, jaw tension, smile/frown, blink and gaze channels. Phoneme/viseme mouth articulation remains a separate channel group so expression cues do not replace speech shapes.
- The Production Control Center exposes an emotion-beat JSON editor. Generated acting is automatically loaded into the Live Digital Actor Stage for the matching character; normalized gaze channels drive matching left/right iris objects as well as compatible eye controls. The Blender importer recognizes additional facial shape-key names; the Stage recognizes common ARKit-style aliases.
- Hifield's procedural Blender character blockout now creates starter shape keys for brow furrow, cheek raise, eye squint/widen, nose wrinkle, upper-lip raise, jaw tension and smirk in addition to the existing mouth and brow controls. These are simple stylized deformations, not anatomically accurate facial muscles.
- API: add `emotion_beats` to `POST /api/v1/platform/pipeline/plans/{plan_id}/dialogue-corrections/{candidate_id}/acting`. Retrieve the combined acting and facial performance document from the existing `GET .../acting` endpoint.
- This is authored acting direction, not emotion detection from voice, text or facial biometrics. Generic channels only produce visible changes when the selected GLB/Blender rig contains corresponding morph targets or shape keys. Gaze requires compatible eye controls; no learned facial motion capture, muscle simulation, phoneme-level forced alignment or automatic psychological inference is claimed.


## Film-Wide Audio-Visual Synchronization Engine
- Authenticated plan endpoints: `POST/GET /api/v1/platform/pipeline/plans/{plan_id}/audio-visual-sync` and `POST .../audio-visual-sync/approve`.
- Builds a sequential picture timeline from the plan's actual completed shot durations and compares it with active dialogue, music, sound-effect and ambience asset positions/durations.
- Links each active dialogue asset to its saved unified acting track by dialogue asset ID. Reports acting duration drift, word/phoneme timing that extends beyond the audio take, missing acting tracks, dialogue extending outside available picture, same-character dialogue overlaps and soundtrack cues that extend beyond the film.
- Pending dialogue correction candidates and archived backup takes are excluded from the active timeline. Report includes per-shot and per-audio timing, picture coverage, acting keyframe/word/phoneme counts and prioritized recommendations.
- Human approval is a release gate for final assembly. Warnings require explicit acknowledgement. Approval is bound to a SHA-256 manifest of shot jobs, active and pending audio asset records, and acting tracks; changes make the report stale and require a fresh review. Readiness reports the next sync action.
- This is a metadata/timeline audit, not waveform cross-correlation, speech diarization, visual lip-motion measurement or proof that the visible actor is speaking. Dialogue overlaps may be intentional. It does not retime or alter the EDL, audio, acting or footage. Human review remains required.
- The engine does not yet automatically shift dialogue, generate missing acting tracks, retime phonemes, or repair picture/audio; it proposes targeted corrections for the editor.


## Intelligent Audio-Visual Sync Correction Director
- POST `/api/v1/platform/pipeline/plans/{plan_id}/audio-visual-sync/correction-plan` creates a targeted correction plan from the latest account-owned synchronization review. The endpoint refuses missing or stale reviews.
- Proposes bounded actions for audio tails outside picture, same-character dialogue overlaps, missing acting tracks, acting-duration drift, speech timing beyond the audio take and incomplete picture shots.
- Audio-tail proposals include a suggested start/duration and estimated trim amount. Acting drift proposals include a conservative preview rate; dialogue overlap is never auto-shifted because the overlap may be intentional.
- Integrated into the Film Pipeline Console with prioritized correction proposals and safety notes.
- Advisory only: it does not modify audio files, timeline asset records, acting tracks, picture or the EDL. A human editor must make and review each change, then rerun synchronization so the release gate uses current sources.
- It does not perform waveform cross-correlation, automatic lip-motion measurement, forced phoneme alignment or automated timeline edits.


## Visual Lip-Sync Verification Engine
- Authenticated endpoint: `POST /api/v1/platform/pipeline/plans/{plan_id}/shots/{shot_id}/visual-lip-sync` with an active `dialogue_asset_id`, optional `sample_fps` (0.5–4, default 2) and `tolerance_seconds` (0.05–1, default 0.22).
- The endpoint verifies plan and dialogue ownership, loads the associated audio-timed word boundaries, maps them from the plan timeline into the selected shot's local time, then samples the completed shot with FFmpeg.
- A configured vision model estimates face visibility and mouth aperture (closed-to-open) from ordered frames. Hifield compares mouth-aperture transitions and closed-mouth samples against timed speech windows, returning evidence, a bounded advisory score and findings.
- The Film Pipeline Console exposes shot ID and active dialogue selection, the analysis action, score and review findings.
- Requires FFmpeg/ffprobe, local media access, `HIFIELD_API_KEY` and a vision-capable `HIFIELD_VISION_MODEL`. Vision provider costs apply; live provider analysis has not been verified by CI.
- This is sparse visual triage, not phoneme-level lip-reading, speaker identification, exact audiovisual offset measurement, or automatic correction. Profile views, occlusion, small faces and subtle/stylized animation can make the result uncertain. Human review remains mandatory.


## Automatic Lip-Sync Correction & Retiming Engine
- Visual lip-sync verification reports are persisted per account, plan, shot and dialogue take with a source fingerprint covering the completed video job, video URL, dialogue asset and acting-track identity.
- POST /api/v1/platform/pipeline/plans/{plan_id}/shots/{shot_id}/visual-lip-sync/correction creates a non-destructive correction plan from the latest current visual report. It can recommend a facial-track rebuild review when the mouth appears static/closed, or a replacement-shot review when the speaking face is not sufficiently visible.
- A director-confirmed timing offset (manual_offset_seconds, bounded to ±1.5 seconds) creates a separate preview of the unified acting track. The preview shifts audio-timed word spans, estimated phoneme/viseme spans, facial keyframes, body/facial acting keyframes and authored facial beats while preserving the original track.
- GET /api/v1/platform/pipeline/plans/{plan_id}/visual-lip-sync/corrections/{correction_id} retrieves a saved candidate. POST .../approve requires a human approval note and a still-current source fingerprint; it saves a new acting-track version and retains the original.
- The Film Pipeline Console exposes the offset field, correction recommendations, preview metadata and explicit approval. An approved track is connected to the Live Digital Actor Stage. The original footage, dialogue audio and EDL are not edited.
- After approval, rerun visual lip-sync verification and film-wide audio-visual synchronization; the previous sync release review becomes stale when the new acting version is added.
- Tests cover offset bounds, positive/negative shifts, original-track immutability, insufficient visual evidence, account scoping, approval persistence and stale-source rejection.

Limitations: Sparse vision samples cannot infer a reliable phoneme offset, so a director-confirmed offset is required; a global shift cannot fix local timing drift or coarticulation. Word boundaries are audio-timed, but phoneme boundaries are estimated within words. Facial-track rebuild and replacement-shot findings are recommendations for existing workflows, not automatic generation actions. Visible corrections depend on the selected character rig having compatible morph targets and must be reviewed before export.

## Intelligent Facial Performance Reconstruction
- Added `engine/app/facial_reconstruction.py` to rebuild facial animation from the unified dialogue acting timeline.
- Reconstructs speech articulation from timed phoneme/viseme sequences, with neighboring-viseme crossfades (coarticulation) to reduce abrupt mouth-shape changes.
- Combines speech-owned mouth articulation with director-authored emotional beats and expression channels. Adds contradiction guards and temporal smoothing for non-articulation controls.
- Adds canonical controls for mouth pucker/funnel, lip press, tongue, lower lip and teeth, with Hifield and ARKit-style target aliases.
- Character-specific rig profiles are accepted by the acting API and Film Pipeline Console. Example: `{"profile_id":"MayaRig-v1","expression_gain":0.9,"disabled_channels":["nose_wrinkle"]}`.
- Unified acting responses include reconstruction diagnostics, rig target aliases and per-frame facial/body channels. Stage and Blender importers support the additional controls.
- Limitations: phoneme boundaries are estimated within audio word timestamps, not acoustic forced alignment. Emotional beats are authored, not inferred. Rig aliases are suggestions; visible results require matching blendshapes/shape keys. This is deterministic reconstruction, not a trained facial-motion model or muscle simulation.


## Advanced Facial Acting Intelligence Engine

- The unified dialogue acting pipeline now adds an authored facial-director pass after phoneme reconstruction. Beat direction supports asymmetric left/right expression bias, eye-contact/gaze intent, and brief micro-expression accents while preserving speech-owned jaw/viseme channels.
- Character rig profiles can tune `asymmetry_gain` and `micro_expression_gain` from 0–1. The acting report exposes the generated facial channels and a summary of authored beats, gaze cues and micro-expression frames.
- Existing emotion beats continue to use `emotion`, `start_seconds`, `end_seconds`, `intensity`, `gaze_x` and `gaze_y`; optional fields are `asymmetry` (-1 to 1), `eye_contact` (boolean), `micro_expression` (supported emotion), and `micro_expression_seconds` (within the beat).
- This is deterministic authored animation direction, not emotion recognition or learned acting. Left/right morph targets and eye controls must exist on the rig; no eye-target IK, muscle simulation, facial capture or live asset playback validation is included.


## Full-Body Emotional Acting & Reactive Character Intelligence

- Unified dialogue acting now passes the reconstructed facial timeline through a full-body direction layer. It coordinates authored emotion with posture, head motion, shoulders, arm gestures, gaze and timed reaction cues.
- Optional emotion-beat fields: `gesture` (`open`, `restrained`, `defensive`, `point`, `reach`, `withdraw`, `grounded`), `reaction` (`partner_speaks`, `interruption`, `reveal`, `threat`, `silence`, `touch`), `posture` (`upright`, `forward`, `withdrawn`, `relaxed`), and normalized `gaze_x`/`gaze_y`. Existing facial fields remain supported.
- Character profiles can set `body_emotion_gain` and `body_gesture_gain` from 0–1. API diagnostics report emotional, gesture and reactive frame counts.
- This is additive procedural direction, not automatic perception of scene events or partner speech. Cues must be authored/timed; physical interaction, IK, balance and rig-specific calibration remain separate systems. Real Blender and browser playback on production rigs still require validation.


## Intelligent Multi-Character Reactive Acting

The reactive choreography director adds reviewable actor-to-actor attention and reaction cues over an existing `hifield_multi_character_choreography_v1` track. It coordinates speaker/listener attention, anticipatory turn-taking, overlapping-dialogue interruptions and recovery, authored scene-event reactions (reveal, threat, silence and touch), per-character reaction gain, and advisory camera-coverage warnings.

Authenticated plan endpoints:
- `POST /api/v1/platform/pipeline/plans/{plan_id}/reactive-choreography`
- `GET /api/v1/platform/pipeline/plans/{plan_id}/reactive-choreography`

The POST body contains `choreography`, optional `reaction_events`, `actor_profiles`, and `camera_shots`. The endpoint is scoped to an authenticated account's production plan and persists the generated report. Each directive includes actor, time, duration, attention target, authored emotion/gesture/posture, intensity and a human-review flag. The original choreography is not mutated, and no animation or edit is automatically approved or applied.

Limitations: the engine uses supplied dialogue timing and authored events; it does not understand dialogue semantics or infer emotion. Attention targets are actor names and require a downstream rig/stage adapter to become eye/head rotations. Camera warnings rely on supplied visible-character metadata, not rendered-frame inspection. Shared IK, contact, collision avoidance, balance and automatic animation application remain separate pending work.

### Reactive acting on the 3D Stage

The 3D Stage accepts a saved `hifield_reactive_choreography_v1` report in its Reactive Acting panel. Paste the report returned by the reactive-choreography API or loaded in the Production Console. During timeline playback, active speaker/listener attention directives orient procedural stand-in heads and actor facing toward their named targets; compatible GLB rigs receive additive head/neck rotation when matching bones are found. Select the Reactive speaker follow camera preset to have the virtual camera follow the currently active speaker cue, falling back to a two-actor stage view between dialogue turns. Clear the report to return to the original choreography preview.

This is a preview adapter, not full facial/body retargeting. It does not yet map every emotion/gesture to a rig-specific morph or motion clip, and bone axis conventions vary by asset. Validate each production rig before export; source choreography and animation files remain unchanged.

## Rig-Specific Digital Actor Performance & Animation Export

- `build_actor_animation_package` merges an actor's existing procedural body track, facial/lip-sync track and authored reactive choreography into a portable `hifield_actor_animation_v1` package with a shared FPS/timeline, per-actor keyframes and event annotations.
- Each actor package includes configurable bone aliases and facial morph aliases. The Blender importer targets the selected armature, applies available body channels and morph targets, and reports unmapped controls rather than silently claiming complete rig coverage.
- API: authenticated `POST /api/v1/platform/pipeline/plans/{plan_id}/actor-animation-export` accepts the latest reactive report plus actor performance tracks and optional rig profiles. `GET .../actor-animation-export` retrieves the latest saved package.
- Export is a deterministic procedural animation handoff, not motion capture. Validate bone axes, rest pose, morph deformation and timing on each actual character asset. IK, foot locking, balance, collision and physical contact remain separate work.


## Phase 9 — Physical Interaction & Motion Solver
- Multi-actor interaction planning solves synchronized stage-space actor separation, analytic two-bone arm reach targets, static prop contact targets and planted-foot anchors from choreography.
- Reach-limited contacts now include per-frame balance guidance, support-foot metadata and a bounded recommended pelvis/root shift. The recommendation is advisory and is not applied automatically.
- The Live Digital Actor Stage visualizes elbow/wrist and foot-contact markers and reports collision corrections and reach/balance warnings.
- The solver preserves source choreography and writes a project-scoped JSON report for inspection.
- Limitations: actor collision is a 2D stage-footprint approximation; arm IK outputs world-space joint targets rather than calibrated rig-space bone rotations; foot locks do not solve ankle orientation or terrain; props are static contact points without grasp physics, mass, attachment or dynamics; balance shifts are advisory; review the solved motion on the actual character rig.

## Phase 10 — Advanced Camera & Stage Intelligence
- Camera paths can be generated from interpolated actor blocking with dolly, truck, crane, orbit, tracking and push/pull moves, including position, look-target and FOV keyframes.
- Camera safety supervision evaluates actor silhouette proxies against a configurable safe frame and checks camera-to-subject sightlines against supplied spherical obstruction proxies.
- Optional automatic safe framing iteratively widens the camera path and records the number of adjustments; the API returns safety warnings with the saved camera path.
- The Stage workbench exposes the safe-framing option and displays camera safety warning counts and details.
- Limitations: safe framing uses actor position/height proxies, not actual mesh bounds; obstruction tests require manually supplied proxies and do not ray-trace the scene graph; no lens distortion, depth-of-field, focus pulling, camera rig collision or semantic shot selection is implemented. Human review remains required.


## Phase 11 — Integrated Film Production Pipeline
- The existing orchestration and autonomous worker pipeline is complemented by a consolidated plan-level release dashboard: `GET /api/v1/platform/pipeline/plans/{plan_id}/release-readiness`.
- The endpoint combines shot-job completion, saved dialogue/music/SFX assets, identity references, continuity approval, technical quality approval, director approval and film-wide audio-visual synchronization approval.
- It reports ordered production stages, missing shots, failed shots, blockers, advisory warnings and a recommended next action. The Production Console exposes the report through **Run integrated release checklist**.
- Rendering remains a separate explicit action after release gates are current. The existing assembly endpoint still produces the EDL and can queue the FFmpeg render; the dashboard does not silently generate media, approve reviews or start billable jobs.
- Existing production worker execution, saved audio assets, EDL assembly and render status endpoints remain the execution path. Provider credentials, FFmpeg and a running worker are still required for actual production.

## Phase 12 — Unified Film Intelligence & Release QA
- Added `engine/app/release_readiness.py` to consolidate mandatory and advisory review states in the `hifield_release_readiness_v1` report.
- Mandatory export gates: completed shots, canonical identity references, current continuity approval, current technical quality approval, current director approval and current audio-visual synchronization approval.
- Stale mandatory approvals are treated as blockers. Semantic film understanding, film-level story intelligence and script-to-film verification are included as advisory review states; they never silently replace mandatory technical or human approvals.
- The evaluator is deterministic, non-destructive and covered by unit tests for clean release, stale approvals, missing approvals, incomplete shots, advisory-only warnings and missing identity references.
- A ready report is a release checklist result, not a guarantee of artistic quality, render success, legal clearance or distribution compliance. Human review remains mandatory.


## Phase 13 — SaaS & Commercial Platform Foundation
- Account-scoped plan catalog, subscription records, internal credit wallet, immutable/idempotent credit ledger, and credit reservation/capture/release lifecycle.
- Authenticated billing account and usage surfaces distinguish Hifield credits from provider credits. Reservation endpoints fail closed when the wallet has insufficient balance.
- Signed webhook ingress verifies HMAC signatures and deduplicates provider event IDs. It intentionally does not activate paid plans or credit wallets until a provider-specific settlement adapter is configured and verified.
- Proposed Creator/Studio prices are catalog placeholders, not an active checkout offer. No card processing or paid subscription activation is enabled.

## Phase 14 — Production Infrastructure & Security Readiness
- Added an authenticated security posture endpoint that reports implemented foundations and explicit pre-launch blockers.
- Public launch remains blocked pending tenant-ownership migration/audit across legacy project and media routes, rate limiting, MFA/account recovery, token rotation, managed secret storage, private object-storage controls, malware scanning, distributed queue, monitoring, backups/recovery drills and external penetration testing.
- SQLite remains the current persistence/queue foundation; this is not a horizontally scalable production deployment.

## Phase 15 — Proprietary AI Research & Model Lab
- Added an account-scoped experiment registry supporting adapter evaluation, prompt optimization, LoRA, fine-tuning and pretraining experiment definitions, plus versioned evaluation records and limitations.
- Current model registry describes third-party provider adapters. No proprietary foundation model, training dataset, training run, benchmark result or model weights are claimed to exist.
- Actual model training requires approved datasets, rights/provenance controls, GPU infrastructure, training/evaluation runners, safety testing and reproducibility workflows. The registry records experiments; it does not execute training.

### Phase 13–15 API surface
- `GET /api/v1/platform/billing/plans`, `GET /api/v1/platform/billing/account`, `POST /api/v1/platform/billing/subscribe`
- `POST /api/v1/platform/billing/credits/reservations` and reservation `/settle` / `/release`
- `POST /api/v1/platform/billing/webhooks/{provider}` (HMAC verification and deduplication only)
- `GET /api/v1/platform/security/posture`
- `GET /api/v1/platform/research/models`, `POST /api/v1/platform/research/experiments`, `GET /api/v1/platform/research/experiments`, and experiment `/evaluations`
- Commercial/research schema is initialized by the API startup hook. The current API is a development foundation, not production payment processing or a launch certification.


## Production security status

The API now requires bearer authentication on protected `/api/v1/*` endpoints and `/media/*`, with explicit public exceptions for account registration/login, the plan catalog, signed billing webhooks, and worker-secret callbacks. Project-scoped routes reject projects not owned by the authenticated account. Baseline browser security headers and conservative in-process request limits are enabled.

**This is not a production security certification.** The current limiter is process-local and must be replaced by a shared gateway/Redis limiter before horizontal scaling. Render queue records and rendered MP4 downloads are owner-scoped. Other generated media URLs are authenticated but still need per-object tenant ownership before cross-account isolation can be considered complete. MFA, account recovery, refresh-token rotation/revocation, managed secrets, private object storage, malware scanning, distributed workers, backup/restore drills, centralized audit logging and external penetration testing remain launch blockers. Existing legacy projects with no owner are intentionally not assigned to an account automatically.

Do not expose Hifield to public users or store sensitive customer media until the remaining ownership and deployment controls are implemented and independently tested.
