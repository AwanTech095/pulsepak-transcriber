# Web offline recording: implementation and acceptance

**9 November retest:** user confirms offline page reload now retains its design
after the cache correction. OFF-01 is user-reported passed. This closes the reported
styling defect, not all remaining edge-case/browser acceptance items or deployed
hosting validation. Production HTTPS/origin/routing/storage configuration and a
deployed acceptance run remain required.

**9 November cache correction:** user confirms steps 3-5 of the real-service
walkthrough passed: capture/preview, saved-draft and queued-audio restoration,
reconnect upload and actual transcription. Offline page reload instead lost
styling. The CSS served by preview 4173 has `Vary: Origin`; old request-sensitive
cache matching could miss a precached stylesheet. Old network-first HTML caching
also allowed the cached document and hashed assets to belong to different builds.
No browser network trace establishes which mechanism caused that particular load.

Replaced that shell mechanism with an exact build-generated file list and unique
release cache. Validate all resources/content types before activation, keep HTML
and CSS/JS together, use cache-first public assets with header-independent lookup,
and retain two prior releases for older open tabs. API responses remain excluded.
Readiness now checks that every manifest file is present before showing Offline
ready. Failed installs retain the previous complete version. IndexedDB recordings
and queue handling are unchanged by this correction.

Current verification: 29 frontend checks (12 storage/sync, 8 cache regression,
9 rendered controls); production build passed. HTTP check against actual preview
4173 verified its generated worker and all 10 matching resources/MIME types and
confirmed CSS Vary: Origin. Browser visual reload with the fix remains pending.
Earlier v3/21-test notes below describe the previous milestone.

**Update/retest:** while online, stop the preview server; run `npm.cmd run build`
then `npm.cmd run preview` in frontend. Open the same 4173 origin, hard-refresh
online once and wait for Offline ready under On this device. Set Network Offline
and use a normal reload (Ctrl+R), not an offline hard reload. Confirm the full
layout/fonts/logo remain. Do not clear site data or IndexedDB to update the worker.

**9 November user feedback:** user reports an offline recording was saved and
uploaded after connectivity returned. This is partial manual evidence; refresh,
browser reopen, playback and duplicate counts are not all confirmed. Port 8013
returns fixed mock transcripts by design, so its repeated sample text is not a
real-transcription failure. Added an explicit test-mode banner (restart helper to
pick up its config flag). For real ASR use normal backend 8001 with production
frontend preview 4173, described below; that incurs API billing on Send/reconnect.
Review and speaker intervals now share one audio player, reset on selection.

7 November 2026. User clarified that offline capability, diarization and clinical
extraction must be completed before the report is finalized. This milestone is
offline recording/sync only; other tracks are not implemented implicitly.

## Current behavior

- Existing microphone start/pause/resume/stop produces a preview. Completed audio
  and metadata save to IndexedDB before the app labels the draft saved or enables
  Send. This works without provider connectivity; inference still needs connectivity.
- The recording's upload UUID is allocated with its draft and retained through
  restoration/queuing. Legacy saved drafts receive an ID transactionally.
- Moving a draft into the upload queue is atomic. Duplicate sends from restored
  tabs keep one queued identity without replacing accepted local bytes. SHA-256
  distinguishes different audio even when its size matches; conflicting local
  audio/metadata under the same ID is rejected. A stale
  tab cannot recreate an already-sent draft after queue removal. A second tab's
  new draft cannot silently overwrite a different unsent draft.
- Queued audio has local playback under On this device. Pending upload and the
  actual uploading item are distinguished. No progress percentage is fabricated.
- Upload receipt must match the recording ID and contain a status before the
  browser removes its pending copy. Receipt means server storage, not successful
  transcription. Network/conflict/invalid-receipt failures retain local audio.
- Reconnect and Sync now reuse the saved ID/bytes. Backend recovery triggers a
  sync even if navigator.onLine never changed. Processing retries remain explicit;
  this client does not automatically repeat failed paid inference.
- HTTP 410 removes a stale queued copy of a confirmed-deleted recording, without
  regenerating its ID. Server tombstone/conflict safeguards remain unchanged.
- Startup storage failures block new capture until Retry storage succeeds, so an
  unread old draft cannot be blindly replaced. Failed saves show Draft not saved,
  Retry save and Download audio copy; Send stays disabled until persistence succeeds.
- Production service worker caches each complete build's shell, local fonts and logo. API requests
  are excluded. Development Vite mode does not install the production worker.

The app supports one unsent draft plus multiple intentionally queued recordings
per browser origin. It does not promise active microphone recording survives tab
closure/crash. Browser private mode, quota, eviction or clearing site data can
remove local storage. Localhost/127.0.0.1 or an appropriate secure deployed origin
is required for supported microphone/service-worker behavior. Intended browser
for the first acceptance pass is desktop Chrome; cross-browser support is not yet
an executed test result. Web capability does not implement Android or offline AI.

## Verification completed

- **21 frontend checks passed:** nine rendered-control checks and twelve
  IndexedDB/sync tests. Storage tests use fake-indexeddb in Node, not on-disk Chrome
  persistence. They cover v1 migration, reopened connections, legacy-ID races,
  duplicate sends, stale tabs, cross-tab draft conflict, transactional rollback,
  quota/retry, network retry with same ID, bad receipts, 410 and 409/offline behavior.
- TypeScript/Vite production build passed after fixing an overly narrow callback
  default type caught by tsc. No backend code or accepted prompts/models changed.
- Service-worker VM check passed shell/fonts/logo precache, offline shell/font
  fallback, API bypass and old-own-cache cleanup. This is not a browser acceptance run.
- Earlier same-day selected 104 backend checks remain separate backend evidence.
  They are not 104 new offline browser cases and were not rerun for frontend-only work.

Dependency: fake-indexeddb is dev/test only. Installation required normal npm cache
access after sandbox EPERM. npm audit reported three high-severity development
dependency findings involving Vite/PostCSS/source-map-js, with no automatic fix
offered; they are outside this offline change and not a clean security-audit result.
No forced dependency upgrades/security setting changes were made. This remains
a local prototype, not hardened public deployment.

## Browser acceptance: not yet completed

The previous Computer Use attempt stopped because it could not verify the current
browser URL. This turn's inventory still showed an unrelated Chrome tab; the user
was asked to open the local test preview before further browser interaction.
Do not interpret the Node/VM checks as microphone, refresh, close/reopen or browser
network-conditions acceptance. Preserve each actual outcome and screenshot.

An isolated preview is available while the assistant's test server is running at
**http://127.0.0.1:8013**. It serves the production build, synthetic records and
mocked providers from outputs/offline-acceptance/fixture. It never reads the real
key or real main_app data. Normal app setup remains unchanged on 8001/5173; do
not confuse this fixture with real transcription or report linguistic results.

For normal production-style testing, keep the normal backend on 8001, run
`npm.cmd run build` then `npm.cmd run preview` inside frontend and use its reported
address (normally 127.0.0.1:4173). That normal backend can make billable calls after
reconnect; the separate fixture on 8013 is preferable for recovery tests.

### Walkthrough / acceptance ledger

Load online first; allow service-worker setup and reload once online. Use the
same exact origin throughout; localhost and 127.0.0.1 or different ports do not
share IndexedDB. Use permitted synthetic/staged audio and handle microphone
permissions yourself. Record browser/version, build, tester and date for each case.

| ID | Steps | Expected result | Actual/outcome |
| --- | --- | --- | --- |
| OFF-01 | Load production app online; set Chrome DevTools Network to Offline; reload | Cached app shell/logo/fonts load | USER-REPORTED PASS after cache correction, 9 November; original styling failure retained in history above |
| OFF-02 | Offline: consent; start, pause, resume, stop; preview | Usable capture, correct pause behavior and playable completed draft | USER-REPORTED PASS, 9 November |
| OFF-03 | Refresh after Draft saved, before Send | Same draft/audio/metadata restored; not automatically submitted | USER-REPORTED PASS, 9 November |
| OFF-04 | Queue while offline; refresh; play under On this device | Same queued item and playable audio remain | USER-REPORTED PASS, 9 November |
| OFF-05 | Close/reopen while connectivity remains absent | Draft/queue persists; no false received/transcribed state | NOT RUN |
| OFF-06 | Restore connectivity | One logical job received; local queue reconciles; no duplicate inference | USER-REPORTED PASS for visible one-recording reconciliation and real transcription; provider request count not instrumented |
| OFF-07 | Interrupt upload, then reconnect/retry | Local copy retained until receipt; same UUID accepted once | NOT RUN |
| OFF-08 | Open same saved draft in two tabs; Send in both | One identity; no silent replacement or second logical upload | NOT RUN |
| OFF-09 | Backend unavailable then available while browser stays online | Queue retained, backend recovery triggers sync | NOT RUN |
| OFF-10 | Storage failure/full quota; restore storage and Retry save | No false saved state; playable/downloadable audio; save then Send works | NOT RUN |
| OFF-11 | Deny microphone permission | Useful refusal message; no false recording/draft | NOT RUN |
| OFF-12 | Confirm deletion on disposable data, then try a stale queued ID | No resurrection/new ID; other records remain intact | NOT RUN |
| OFF-13 | Process/review/save/approve/export after sync | Existing online transcript workflow remains usable | NOT RUN |

DevTools Offline is tab-specific; closing its tab may reset emulation. For OFF-05
ensure connectivity remains absent on reopen; do not infer persistence failure
merely because restored connectivity immediately syncs the queue. Local loopback
reachability and navigator.onLine are different from provider internet availability.

The offline milestone is not accepted until these browser cases have recorded
outcomes. Fix observed failures before moving to final integration/report claims.
