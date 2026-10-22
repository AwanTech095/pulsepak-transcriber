# Frontend based on the supplied design

The 19 October design reference is `pulsepak-transcriber-frontend.zip` in the
repository root. Its navy sidebar, blue controls, pale background, card borders,
spacing, recorder layout, inline SVG icons, white PulsePak mark and Plus Jakarta
Sans typography are reused in the working React app. Font files and their OFL
license are bundled locally. Original ZIP remains unchanged.

The patient card's position now contains real recording details and saved
recordings. Consultations and Reviews are working navigation items. Search
filters recording filenames. Counts and connection indicators come from actual
jobs/connectivity. Patient queues, appointments, follow-ups, FHIR, analytics,
live prompts and speaker/timestamp displays are omitted for the agreed prototype.
No authenticated doctor identity is implied by the local workspace label.

## Run the real app

In a terminal at the repository root, restart the backend if already running:

```powershell
.\backend\.venv\Scripts\python.exe backend\run_main_app.py
```

In a second terminal at the repository root:

```powershell
cd frontend
npm.cmd run dev
```

Open **http://127.0.0.1:5173** (or the port Vite reports if occupied). Use the
same address when testing saved local drafts; browser storage belongs to that
origin. The backend remains on port 8001 and loads the existing backend `.env`.
No key is entered into the frontend. Normal transcription/translation uses API
billing. Existing accepted backend models and prompts are unchanged.

For a production-build offline-shell check, stop the dev server, run
`npm.cmd run build` then `npm.cmd run preview` inside `frontend`, and use its
reported address (normally http://127.0.0.1:4173). The service worker is enabled
only in production builds. Visit online first so the shell, logo and fonts cache.

## Walkthrough

1. Compare the sidebar, logo, blue recorder, cards and typography with the supplied
   design. Confirm **Connected** appears when the backend is running.
2. Confirm consent before selecting a permitted audio file or starting recording.
   Test Start, Pause, Resume and Stop. Listen to the preview before sending.
3. A completed recording/file draft saves in this browser's IndexedDB. Refresh
   before Send to verify restoration. Active microphone capture is not crash-safe;
   finish recording before refreshing. The browser warns about active recording
   and unsaved transcript edits where supported.
4. Click **Send for transcription** once. Follow the real processing stage. Open
   the result in Reviews, play the audio, and compare both transcripts.
5. Edit source or English, **Save draft**, then **Approve saved revision**.
   Approval/export are disabled with unsaved changes. Editing source does not
   automatically retranslate English; review both fields.
6. Download TXT and formatted HTML for the current and an earlier saved revision.
   Confirm the revision and draft/approved status in the downloaded file.
7. Open the same review in two tabs. Save in one; after the other polls, it must
   warn about a newer revision, retain local text and require reload. Switching
   recordings with unsaved edits asks before discarding them.
8. In the production preview, disconnect internet after initial load. Complete a
   recording, **Queue for transcription**, refresh and check the device queue.
   Reconnect; sync should use the existing UUID, without duplicating the job.
   Actual transcription requires connectivity to the provider. A browser can
   remain online while the backend is down; **Sync now** retries queued uploads
   once it is available again. Failed processing requires an explicit retry.
9. For deletion use a disposable sample: cancel once, then confirm and check that
   it disappears after refresh. Other records must remain. Do not delete the
   advisor's demonstration sample. This step permanently removes server history.

Browser/device storage has normal quota/private-mode/clearing limitations.
Processing is server-side; no inference happens while offline. API keys and raw
provider evidence remain on the backend. No diarization workflow is enabled.

## Verification performed

- TypeScript/Vite production build passed with bundled fonts and logo.
- `cd frontend; npm.cmd test`: 8 static-render checks for consent/storage gating,
  active capture controls, durable-draft send gating, dirty/stale protections,
  exact saved-revision actions, missing audio and partial-stage retry. These are
  Node/React render checks, not interactive browser tests.
- Actual `frontend/src/api.ts` functions passed an HTTP flow against a separate
  fixture backend on 8012: synthetic upload with automatic language, mocked ASR
  and English, versioned save, stale 409, approval, revision history and TXT/HTML.
  Built CSS/JS, all five fonts and the logo returned HTTP 200. No live provider
  calls or real records were involved. Diagnostic helpers/results are ignored
  under `outputs/`; they are not part of normal startup.
- Service-worker code passed an isolated Node VM cache check for initial shell,
  five fonts and logo, offline shell/font fallback, API bypass and removal of
  obsolete PulsePak shell caches while retaining an unrelated cache. This is
  cache-handler evidence, not a browser offline/IndexedDB acceptance result.
- No browser was available through the computer-use tool (in-app browser and
  Chrome both unavailable). Visual fidelity, microphone permissions, actual
  MediaRecorder/IndexedDB/offline events and real recording acceptance therefore
  remain for the walkthrough above. The full module is not declared accepted yet.

The earlier 87 backend checks remain backend evidence; this frontend milestone
does not change backend implementation, models or prompts.
