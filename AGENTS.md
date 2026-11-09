# Shared project context

- CURRENT 9 November publication: user explicitly requests committing and pushing
  current prototype work to main before clinical extraction. Commit message:
  Implement offline recording and sync. Includes offline persistence/sync and
  release-consistent cached shell, earlier separate speaker-review/UI work and docs.
  Fresh checks: 104 selected backend tests, 29 frontend tests and production build
  pass. Credential/file audit passes. Offline browser acceptance remains limited to
  user-reported cases in docs/offline-capability.md. No extraction implementation,
  paid API requests, credentials, recordings, databases or outputs in this update.
  Next milestone is bounded clinical extraction, developed step by step.

- 9 November retest: user confirms offline styling/reload fix now works. OFF-01
  ledger marked user-reported pass; previously confirmed capture/persistence/sync
  remain accepted for the walkthrough. Deployment is not yet tested: explain HTTPS,
  exact build/dist assets at root, API routing, stable origin, persistent backend
  data, access control and deployed browser checks. Do not claim public-deployment
  readiness or that remaining edge-case tests all passed. No deployment authorized.

- CURRENT 9 November CSS/offline shell fix: user confirms real-app walkthrough
  steps 3-5 (capture/draft+queue refresh/reconnect+actual transcription) pass; plain
  offline page reload lost styling. Old SW had Vary-sensitive/global cache lookup
  and non-atomic HTML/assets refresh. Actual 4173 CSS header Vary: Origin confirmed;
  precise failing browser trace not collected. New build-sw.mjs generates release
  ID/exact 10-resource manifest; complete install/MIME+HTML matching before activation,
  cache-first consistent shell/static assets with ignoreVary, API exclusion, two
  retained older builds. useOfflineShell registers/updates/verifies all files and
  shows Offline ready. Npm build now includes worker generation (don't use bare
  vite build). 29 frontend checks/build and HTTP resource check pass; final visual
  offline reload still user retest. Update preview online, hard reload online once,
  wait Offline ready, then test Offline with normal Ctrl+R. Never clear IndexedDB.
  See updated ledger docs/offline-capability.md; other browser cases still pending.

- 9 November user reports offline audio saved/uploaded but repeated transcripts
  and accumulating audio bars on mock preview 8013. Confirmed helper deliberately
  returns fixed sample text, no ASR. Added backend config test_mode bool and helper
  true flag, frontend-only test banner. ReviewAudio reuses/reset/releases one
  player across selection; diarization interval playback shares that ref, no second
  player. 21 frontend tests/build and 26 targeted backend tests pass. Visual result
  pending user/Chrome verification. Recovered latest uploaded test audio losslessly
  to outputs/offline-acceptance/recovered-audio for user-controlled real upload.
  No paid requests/key reads or original audio deletion. Real ASR instructions:
  backend 8001 plus built preview 4173; origins/data stores differ, do not silently
  switch mock to live. Offline manual evidence partial only, not all cases passed.

- CURRENT 7 November DEVELOPMENT FIRST: user corrected report-first order and
  explicitly requests offline work now. Final prototype must include offline,
  independent diarization and clinical extraction before report finalization.
  Focus current turn on Track A; partner ownership question still pending. Added
  stable upload ID at draft creation/legacy restoration, atomic duplicate-safe
  queuing, cross-tab draft overwrite guard, queue playback/upload state, storage
  retry/audio fallback, receipt checks and backend-recovery sync. SW v3. Added
  fake-indexeddb dev dependency, 12 storage/sync tests; 21 frontend checks and
  production build pass; SW VM check passes. See docs/offline-capability.md.
  Real browser acceptance NOT RUN; prior Computer Use ended on unverifiable URL.
  User asked to open isolated http://127.0.0.1:8013 before browser control. Fixture
  backend is synthetic/mock only, no real keys/data; leave real main_app untouched.
  No new backend/model/prompt change, commit or push. Earlier report audit is a
  pre-offline-change baseline, not final integrated proof. Don't call offline done
  based on Node tests. npm audit records unresolved dev-tool findings in guide.

- CURRENT 7 November report-first: user asks to inspect PulsePak_Development_TODO.md
  and current prototype for next report, before more module development. Read
  TODO/code/evidence; created docs/report-deliverable-plan.md and portable automated
  proof in docs/report-evidence/2026-11-07/. Fresh 104 selected backend checks,
  8 frontend render checks and production build pass. Audit is dirty main working
  tree, HEAD d9ddf6f is not the whole tested baseline; source hash/environment recorded.
  Original+English share one revision/approval. Offline code exists but browser
  acceptance still pending; independent diarization quality unresolved; no clinical
  extraction found in this checkout. No formal benchmark found; historical samples
  are development observations. Draft Chapter 7 now; collect browser/screenshots,
  frozen references/scores for Chapter 9; Chapter 8 conditional on portal/template;
  Chapter 10 achieved/partial/future split. User report-first overrides TODO starter's
  instruction to implement offline immediately. Optional scope clarification asked;
  no response at audit completion. Do not implement partner tracks or edit external
  LaTeX/report files implicitly. Target per TODO Nov11, Nov12 contingency unconfirmed.

- 23 October frontend presentation cleanup: user explicitly requests removing
  model/provider/workflow explanations, page captions, sidebar slogan and
  Experimental UI labels. App/AppShell/DiarizationPanel copy simplified; model
  cards, redundant workflow/retention/export captions and speaker disclaimer
  removed. Keep functional titles/controls, consent, error/status messages,
  revision guards, manual role provenance and separate speaker result. Speaker
  JSON button/filename now neutral. Backend experimental metadata and quality
  limitations remain unchanged; no new accuracy/acceptance claim. Eight existing
  frontend checks and production build passed. User visual review next; no push.

- CURRENT 22 October: user/advisor explicitly reauthorized GPT diarization as a
  separate experimental service for midterm demo, superseding earlier withdrawal.
  Implemented main_app/diarization.py with independent speaker_runs table; explicit
  POST diarize, GET result and versioned manual role PUT. UI separate experimental
  panel below normal review/export; model's own rough text/times, interval playback,
  manual roles and experimental JSON. Never attach times to preferred source/English
  or infer doctor/patient from voice. Main review/export unaffected. No auto run/retry;
  completed run reused. Recovery fails active speaker run without another API call;
  deletion waits for active speaker run and purges its evidence. Validated 104 selected
  backend tests, 8 frontend checks and production build (refresh after final changes).
  Live sample selection asked asynchronously; no live output quality acceptance yet.
  See docs/experimental-diarization.md. No commit/push in this implementation turn.

- 22 October publication: user explicitly authorized committing and pushing the
  current prototype to GitHub main for partner collaboration, before later
  midterm-demo changes. Fresh validation: 87 backend tests, 8 frontend render
  checks and production build passed. Remote main fetched for non-force update.
  Exclude backend/.env, local data/audio, outputs and dependencies. Preserve
  separate local-Whisper branch; no integration or provider changes authorized.
  Final browser/real-recording acceptance remains pending. Record push result
  in the user response after remote verification.

- CURRENT HANDOFF 19 October: user provided pulsepak-transcriber-frontend.zip
  and authorized matching its layout, colours, typography and logo while omitting
  unimplemented modules. Reference CSS/icon/logo reused; real recording/upload,
  source/English review, versioned approval/export/deletion connected. Local fonts,
  paused recording, preview and persisted completed capture draft/queue added.
  See docs/frontend-reference-redesign.md for run/test checklist. Production build,
  8 static-render control checks and actual frontend API client against isolated
  synthetic/mock-provider backend passed. Browser tool has no available browser:
  no screenshot/visual/microphone/IndexedDB acceptance claimed. User browser and
  real-recording test are next. Models/prompts/backend unchanged in this milestone.
  Do not restart diarization, expose fake patient queues or use test fixture server
  as the real prototype. No paid calls, real record deletion, key read or push.

- PREVIOUS HANDOFF: user requested remaining backend reliability work, then will
  provide frontend changes, with real-recording test afterward. Local backend
  implementation is ready: private staged intake fixes concurrent UUID overwrite,
  atomic commit/rechecks, safe interrupted intake, source checkpoints/manual retries,
  persisted attempts, stored-audio integrity checks, scheduling failures and
  single-store OS ownership before recovery. 87 selected backend checks pass,
  including mocked synthetic 10-minute full flow. No frontend source change,
  paid request, key read or real user data mutation in this milestone. See
  docs/backend-reliability-and-readiness.md and docs/backend-api-handoff.md.
  Ready for user's frontend material; combined browser/real-recording acceptance
  remains pending, lifecycle browser acceptance unconfirmed. Do not claim report-
  wide/production completion or resume diarization. Prompts/models stay unchanged.

- Latest: user reports exports work after most supplied checks and authorized
  lifecycle. Implemented explicit confirmed DELETE /api/jobs/{id}, loaded review
  token check, active-job protection, safe UUID audio unlink, transactionally
  purge job/revisions/events and minimal UUID/time tombstone (blocks stale reupload
  410). Cleanup failures visible/retryable; interrupted deletes require explicit
  retry. No expiry or approval/export-triggered deletion. Missing audio flagged;
  completed text review/export remains available, retries blocked without audio.
  Minimal editor delete confirmation/status and stale-queue handling added.
  See docs/backend-recording-lifecycle.md. 68 selected tests and frontend build
  pass; user browser check next. No real recordings deleted by assistant.
  Reliability/acceptance is next separate milestone; diarization remains deferred.

- User confirmed versioned review/approval browser behavior works and authorized
  next module. Saved-revision exports now implemented: Reviews.export_snapshot
  reads text/status atomically; export.txt and export.html take revision plus
  optional base_version; current/earlier approval states distinct. UI revision
  selector and TXT/HTML buttons pin loaded version; dirty/stale edits block
  download. No OpenAI calls. See docs/backend-versioned-export.md. User export
  walkthrough is next; lifecycle is a later separate module. Do not resume
  diarization or start deletion/retention without next direction.

- Latest milestone: versioned review/approval implemented in main_app/reviews.py.
  Required base_version concurrency token on PUT review; separate POST approve
  with current revision + token; GET revisions for append-only snapshots/events.
  SQLite transaction protects updates across connections. New text invalidates
  approval; unchanged saves keep it. Legacy ready jobs lazily seed current text
  as revision 1; old unversioned approval is retained as legacy timestamp but
  requires renewed approval. Raw provider evidence preserved. Minimal frontend
  contract adaptation added, retains local edits on conflicts. See
  docs/backend-versioned-review.md. Backend tests and frontend build pass; user
  browser verification next. Export is the next separate module, not started.

- CURRENT DECISION supersedes earlier module-2 directions below: user requested
  undoing diarization integration after problematic live output. Removed main
  app speaker endpoint/config/worker/helper/client/tests and restored generic
  store/standalone helper changes. Preserve experiments/evidence, no database
  deletion. Current prototype is whole-source + English only; no timestamp/role
  promises. Active plan: docs/backend-completion-plan.md. Next proposed milestone
  is revision history/stale-save protection/exact-version approval, followed by
  export, lifecycle and reliability checks. Work one module at a time; do not
  resume diarization without explicit user direction.

- Module 2 live run outputs/backend-diarization/20261018T153216Z-fce5dcd3
  completed; 13 preservation/persistence checks passed. Same 56.68s audio, 29.295s
  request. New automatic output has 20 segments/16 speaker runs vs reviewed
  reference 23/18. Important missed/shifted speaker turns near 51.82-55.27s;
  not accepted final timing. Source/English and previous provider evidence are
  unchanged. See run analysis.md/verification.json. Do not claim backend success
  establishes diarization quality or silently substitute reviewed intervals.

- Latest 18 October decision supersedes the earlier speaker pause below: user
  chose current API setup for now, alternatives to be discussed with instructor.
  Implemented backend module 2 as explicit POST /api/jobs/{id}/diarize on an
  existing completed, unapproved OpenAI source/English job. It runs only the
  diarization API stage; no repeated ASR/translation or text assignment. See
  docs/backend-openai-step-2.md and backend/check_main_diarization.py. 42 selected
  mocked checks pass; live validation is next. Exact-text assignment/UI remain
  later modules. Local detection plan saved, not installed or tested.

- User requested saving the local speaker detection idea for later testing.
  See docs/local-speaker-diarization-test-plan.md: standalone Sherpa-ONNX interval
  evaluation first, then validate a separate audio/text alignment bridge. Plan
  saved only; no install, provider choice or integration authorized by that request.

- Read `readme_chat.md` when resuming work to recover the user discussions,
  accepted decisions, current branch context and outstanding tasks. Consult source
  and Git state for the current implementation rather than trusting older roadmaps.
- The user requested ongoing discussion logging. Before finishing each substantive
  turn, append a dated entry to `readme_chat.md` covering the user's request,
  user-visible discussion/response, accepted decisions versus proposals, files
  changed, actual validation and next actions. Preserve the substance of discussion;
  label summaries as summaries and verbatim quotations as quotations. Do not store
  private reasoning, credentials, or sensitive consultation content.
- Keep API development and the separate local Whisper path distinct unless the
  user requests integration. Check the current branch and working tree first.
- Speaker backend module is paused after user clarified understanding. User now
  proposes manual role assignment and/or local pyannote. These handle different
  jobs: roles versus voice/time detection. Pyannote is a candidate, not yet
  installed/chosen/validated. It returns no transcript anchors; existing GPT-mini
  exact-selection test relied on diarization-model text anchors, so pyannote times
  alone do not establish text alignment. Do not silently resume GPT diarize
  integration or assume text-only GPT can reliably infer words' timing from
  anonymous speaker intervals. See latest discussion log.
  User rejects time-consuming gated Hugging Face setup for current deadline.
  Sherpa-ONNX public GitHub model downloads are a researched local candidate,
  not installed/selected. See docs/diarization-options-and-cost.md for official
  sources and sample-based four-step cost estimate (~$0.20/7 min, ~$0.28/10 min,
  not a fixed fee/ceiling). No provider choice made in that cost discussion.
- Write Urdu/non-ASCII source with apply_patch or explicit UTF-8-safe file I/O.
  Do not pipe Unicode Python source through Windows PowerShell's default native
  stdin encoding: it can replace Urdu with question marks. Verify prompt hashes.
- Work assignments documented as proposed are not accepted assignments. Record
  later corrections and confirmations in the log.
- The user requires step-by-step implementation. Complete and review one milestone
  before starting the next; the full migration plan is backlog, not authorization
  to implement every stage together. Dictionary expansion is on hold; current
  milestone is backend module 1: full-recording OpenAI source and English stages
  in the existing app, now implemented with mocked checks and a successful live
  backend processing sample (outputs/backend-openai/20261018T123000Z-34fa63c3). Source/English,
  raw responses, hashes and persisted SQLite job match. Two wording review notes
  remain; audit then found its source prompt was the wrong historical version.
  Current prompt is restored EXACTLY from successful standalone source run
  20261016T213504Z-1100f7ad, SHA256 dee2ad8bdc337af56e4d6aabe3812477d06cc56373239f500abb6a84008f06ef.
  Translation prompt matched already. See backend/prompts/validated_reference.json.
  Corrected backend retest 20261018T131900Z-d531c768 verified both prompts match
  references, original audio hash matches, and responses/files/SQLite agree.
  18 source/English paragraphs, 16.023 seconds processing. Residual quality issues:
  source details still misheard, some Punjabi wording differs, English Muridke
  shortened to Mureed. Do not claim perfect quality or reintroduce prompt drift.
  Remaining corrections need review. Do not substitute the
  old 0dda387c prompt merely because older notes call it original. Keep steps small.
  User subsequently challenged Punjabi your-form recognition drift. Latest run
  20261018T132915Z-41925519 has the disputed form already in OpenAI raw source;
  app preserves it. Prompt/audio match current reference. Offline request parity
  test passed. Exact provider-internal cause is not proven; do not dismiss it as
  harmless wording or call it deliberate Urdu translation. Next bounded control
  is standalone ASR-only repeat with unchanged user prompt, using backend/.env
  automatically. See docs/punjabi-recognition-investigation.md. No prompt change
  or silent word replacement during that control.
  Standalone control 20261018T134140Z-9efe5f5b correctly preserves Punjabi forms.
  Backend now sends original job filename to OpenAI while retaining UUID storage;
  actual multipart parity test for these different storage paths passes (29 checks).
  Restart backend and use a fresh job for live filename-parity retest. Filename
  causality is NOT established; do not promise this fixes Punjabi recognition.
  User confirmed filename-parity backend run 20261018T134653Z-3bb0e339 works.
  Verified original wire filename, reference prompt, raw/text/SQLite consistency
  and corrected Punjabi forms; 10.844 seconds processing. Preserve this accepted
  configuration. One retest does not establish filename causality. Next separate
  module is backend speaker intervals, followed by exact-text assignment.
  User explicitly wants persistent backend key loading, not repeated
  prompts: backend/.env supplies OPENAI_API_KEY once, ignored by Git. Never print
  or commit it. See docs/backend-openai-step-1.md. No frontend or diarization
  integration in this module. Earlier standalone alignment is complete; see
  docs/transcript-alignment-test.md. The saved sample's manual diarization
  review is complete; do not repeat it. The live timed-turn trial failed user
  accuracy review on short turns 007/009/010/016. Do not integrate crop-based
  retranscription as default. Preserve the successful whole-recording transcript.
  Constrained text-to-turn assignment is implemented as a standalone pilot;
  first live model assignment returned invalid full-coverage indices (134/136 versus
  source/English counts 135/137) and was rejected. A diagnostic review.html now
  exists from the saved response; this is not accepted alignment. Listening
  review did not accept that numeric proposal. User reported last words shifting
  into following turns; numeric errors were inconsistent, so a global +1 is wrong.
  Current revised pilot uses exact phrase selection and code-derived spans;
  run 20261018T111913Z-eb3dedca passed: user confirmed all 18 turns with no notes;
  review hashes, exact reconstruction and saved-response replay verified. See
  review-verification.json in that run. Do not repeat this completed review.
  Next direction is stepwise backend integration; reviewed boundaries do not
  establish general automatic timing, so retain correction controls. Preserve both
  existing source and English wording exactly. See docs/timed-turn-test.md and
  docs/prototype-completion-plan.md. Integration follows successful pilot review;
  do not claim reviewed boundaries validate general automatic accuracy. The user deferred
  the longer translation test. See docs/diarization-timing-test.md; evaluate saved
  audio-derived intervals before attaching them to preferred source/English text.
  The user selected API translation; local Qwen is a later option.
  User explicitly selected gpt-4.1-mini for this experiment. Use
  docs/translation-test.md; do not silently switch models or integrate the UI.
  Read the latest readme_chat.md entry before implementing the next test.
- For API transcriber work, consult `docs/transcriber-report-alignment.md` for the
  Deliverable 1 requirement IDs, page references, scope, gaps and acceptance checks.
  Preserve the distinction between report requirements and implementation proposals.
