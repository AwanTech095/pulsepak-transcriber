# Standalone API transcriber implementation plan

Date: 16 October 2026. Starting code: `main`, `3cb7f69`.
Scope follows the user's latest clarification: finish the transcriber independently
of FHIR record keeping and other unstarted platform components.

## Target workflow

Consent acknowledgement -> record/upload -> durable job -> original transcript
and speaker segments where available -> proposed role mapping -> separate English
translation -> playback/correction -> save revision -> approve exact revision -> export.

The user selected OpenAI as the intended provider. Model candidates, request
differences and sources are in [the research note](../docs/openai-transcriber-research.md).
Speech model choice and the text model for translation/role inference are not yet
validated against account access, sample quality, latency or cost.

## Scope controls

- Use local recording/transcription UUIDs. No patient, encounter or FHIR dependency.
- Keep the current React/FastAPI application and SQLite persistence as the starting
  point. Add migrations/structured records as needed; no prerequisite PostgreSQL,
  Keycloak, Android or full-platform rewrite for this milestone.
- Preserve existing data and raw provider output. Do not replace the review UI or
  discard prior jobs just to switch the provider. Use isolated synthetic test data
  during development; agree provider-specific handling for old Gemini jobs.
- Complete a usable completed-recording workflow first. Live contextual prompts
  are a separate report milestone requiring incremental transcription; preserve
  that backlog rather than adding it to the initial API migration.
- Do not add fine-tuning, clinical extraction, FHIR publication, patient records,
  reminders or analytics in this work. Shared/public hosting and user accounts are
  separate scope decisions; continue loopback-only during local development.

## Phase 1 — Agree contract and establish an OpenAI baseline

**First implementation task. Owner proposed: Developer A (user).**

1. Create `feature/api-openai` from the current API baseline after preserving the
   documentation changes already in the working tree. Do not stash/delete someone
   else's work or force-push. No task branch is created by this plan itself.
2. Add a configurable OpenAI adapter behind the existing main-app provider boundary.
   The separate `backend/transcriber/providers.py` adapter is a starting reference,
   not a drop-in replacement: its result shape differs from `main_app`.
3. Keep the API key backend-only, using environment configuration or a hidden prompt.
   Check the actual project's model access with one permitted short clip. Log safe
   status/usage/timing, never keys/audio contents. No automatic paid tests in CI.
4. Add an explicit evaluation runner for `gpt-transcribe` and
   `gpt-4o-transcribe-diarize` on the same local inputs. Add mock coverage for each
   model's different parameters and output shape. Preserve source-only results if
   optional stages fail. Never silently fall back to a non-diarized result while
   displaying speaker separation as successful.
5. With the partner, prepare a small staged pilot set: single-language examples,
   within-sentence Urdu/Punjabi/English switches, one speaker switching languages,
   two speakers using the same languages, one/three speakers, noise/overlap and
   longer speech. Save human text and speaker references outside Git.
6. Select the default speech mode after comparing text errors, speaker errors,
   completeness, latency and usage. A successful request only proves connectivity.

**Gate:** One controlled OpenAI result reaches the current app without breaking
recording, review or export; candidate requests are reproducible and model selection
has evidence. Account/model access failures remain actionable and do not lose audio.

### Minimum shared contract — proposal to agree before parallel changes

| Object | Required meaning |
| --- | --- |
| Recording | Stable UUID, name/format/size/duration, capture time, consent acknowledgement and audio availability |
| Job | Recording/transcript reference, processing stage, queued/running/succeeded/failed state, execution attempts, timestamps and controlled error |
| Transcript | Original text, optional English text, language hints/detection where supplied, model metadata and human-review state |
| Segment | Stable local segment ID, source text, optional start/end, optional provider speaker ID; absent timing/labels stay absent |
| Role proposal | Speaker ID -> doctor/patient/attendant/unknown plus short supporting evidence; editable, never verified identity |
| Revision | Monotonic version and snapshot of reviewed source, translation, segment assignments and role mapping |
| Approval | Exact revision, approval time and review state; no claim of authenticated clinician identity before identity integration |
| Stage results | Independent transcription/translation/role status and error; raw output retained separately |

Choose one job-state vocabulary and map current UI states deliberately. Job success
and transcript approval are different states. Define optional fields and error shapes
in one backend schema and matching frontend types. Do not invent confidence scores.

## Phase 2 — Integrate speaker labeling and role suggestions

**Backend: A. Review UI: B.**

- Normalize diarization output into speaker segments without treating a language
  change as a speaker change. If ordinary transcription wins the initial pilot,
  keep diarization as an explicit evaluated mode rather than falsifying segments.
- Feed the speaker-labeled dialogue to an evaluated text GPT to propose roles.
  Preserve provider speaker IDs independently of doctor/patient labels. Use unknown
  when evidence is insufficient, and accept more than two participants.
- Add editable speaker-to-role mapping and correction of individual misassigned
  segments. Show source text and playback; segment seeking only when valid timing
  exists. Keep raw versus corrected assignments distinguishable.
- Do not claim role suggestions repair incorrect speaker separation. Test both
  stages separately against known-role recordings. Optional reference voices are
  a later experiment, not a requirement to enroll patient voices.

**Gate:** Known-speaker examples produce inspectable output, reviewer corrections
persist, and inaccurate/absent labels are clearly presented without blocking text.

## Phase 3 — Add separate English translation

**Backend: A. Presentation/review: B.**

- Choose and test an available text GPT for translation and structured role output;
  one model may serve both purposes, but do not assume two separate models are needed.
- Prefer separately retryable stages initially so a role failure does not require
  resending audio or discard successful translation. Keep originals untouched.
- Translate text as spoken; preserve numbers, negation, names and uncertainty.
  Review meaning against human references rather than accepting fluent English.
- Preserve stable segment IDs when requesting per-segment translations; validate
  returned IDs and detect omitted segments. Do not invent timing for translated words.
- Show translation pending/available/failed/not-needed states. Explicit retry should
  reuse the saved transcript rather than purchase transcription again.
- Define the edit policy: after source edits, an older translation/role proposal
  must be flagged for review rather than silently treated as current. Do not
  overwrite the reviewer's corrections with a late automatic response.

**Gate:** Source and translation are separately editable and preserved; stage
failure is recoverable without re-uploading or unnecessarily retranscribing audio.

## Phase 4 — Finish recording, review, revision and export

**Frontend: B. Persistence/version endpoints: A.**

- Add pause/resume, visible duration, consistent recording controls and consent
  acknowledgement. Exercise microphone rejection and supported browser formats.
- Make the review list distinguish waiting, processing, failed, needs-review and
  approved transcripts. Avoid overwriting unsaved edits during polling/navigation.
- Store revision snapshots and use expected-version checks to reject stale saves.
  Save edits and approve the reviewed revision as explicit actions. Any approved
  content change returns it to review, including speaker/role corrections.
- Ensure playback, original/English display and optional speaker labels work together.
  Export the selected reviewed revision with clear approval status and available
  speaker labels. TXT is the existing initial format; agree additional formats later.

**Gate:** Edit -> save -> reload -> approve -> export preserves the correct revision.
Editing approved content invalidates approval. Raw model output remains recoverable.

## Phase 5 — Complete reliability and recording lifecycle

**Server: A. Browser queue/capture: B.**

- Verify completed recordings survive page/browser restart and failed uploads remain
  queued. Persist chunks/recovery metadata if interruption-safe recording is included;
  current capture only reaches IndexedDB after Stop and can lose an interrupted session.
- Test offline reopening using the production build/service worker, not only Vite
  development mode. Exercise real connectivity changes and interrupted acknowledgements.
- Make duplicate submission/retry safe under repeated requests and multiple tabs.
  Keep device/server receipt and processing/review states separate.
- Persist stage attempts and outcomes. Define restart recovery and concurrency claims
  so unfinished jobs cannot remain running forever or execute twice. A separate local
  worker can be introduced for reliable recovery without a platform rewrite; agree
  that change from evidence, not merely to add infrastructure.
- Bound provider retries and expose uncertain completion after timeout. Add separate
  stage retry actions; never blindly re-run all possibly billed stages.
- Define local retention and explicit deletion for audio, outputs and device copies.
  Do not wait for FHIR saving, and do not delete pending/unreviewed work unexpectedly.
  Handle provider-side uploaded-file cleanup according to the selected API path.

**Gate:** Network failures and restarts do not silently lose completed recordings,
duplicate jobs or overwrite reviewed work. Deletion and recovery behavior are documented.

## Phase 6 — Shared release-candidate evaluation

**Both developers, with advisor feedback.**

1. Run regression tests and frontend build, plus browser workflow tests on target devices.
2. Use held-out permitted recordings for code-switch, medical-term/number/negation
   errors, translation meaning, speaker swaps and role suggestions. Do not evaluate
   only on the same examples used for prompt tuning.
3. Measure recording/upload, queue wait, each stage/attempt, retries, total turnaround
   and usage/cost. Agree sample size and acceptance thresholds; none are assumed here.
4. Verify invalid input, no speech, missing configuration, provider errors, double
   sync, restart, stale edit, edited approval, unavailable audio and optional-stage failure.
5. Have the partner reproduce setup on a clean compatible machine. Document model
   configuration, dependencies, key setup, startup, known limitations and test evidence.

**Standalone completion:** The user can record/upload, receive accurate-enough
reviewable text, inspect/correct speaker and role output when available, review a
separate translation, save/approve an exact version, export it and recover from
expected failures. Quality criteria must be agreed and demonstrated. Do not call
the result a deployed multi-user clinical platform or claim all report integrations
complete. Live prompts are still a distinct pending feature phase.

## Collaboration and first work session

Assignments below remain proposed until the two developers accept them.

| Developer A / user | Developer B / partner | Both |
| --- | --- | --- |
| OpenAI evaluation/adapter, shared backend schema, stage jobs/retries/timing, revision persistence and local cleanup | Capture controls/consent, offline/recovery UI, review queue, speaker corrections, approval/export UI and browser checks | Contract agreement, reference recordings, model choice, end-to-end acceptance and PR review |

Suggested branches: `feature/api-openai` and `feature/transcriber-review-ui`, both
targeting `main` through small PRs. Agree ownership of `frontend/src/api.ts` and
shared schema changes. The GPU branch remains independent. Preserve the existing
uncommitted context documents before branching; do not assume they are on GitHub.

**First session:** agree the minimum contract, preserve the baseline, create the task
branches, stage the reference recordings, and connect one short OpenAI result end
to end. B can build against fixtures while A verifies the provider. Complete this
small working path before adding automatic roles/translation and reliability layers.

This turn supplies a plan only. No task branches, migrations, paid requests or
provider-code changes were performed by creating this document.
