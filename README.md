# PulsePak Transcriber

**9 December patient-link backend (branch `feature/backend-patient-link`):** FastAPI
now has authenticated patient endpoints for the Android demo, per the
[partner handoff](docs/PARTNER_BACKEND_HANDOFF.md):

- Firebase ID-token verification (`backend/main_app/auth.py`), configured by
  `PULSEPAK_FIREBASE_PROJECT_ID`; patient routes refuse with 503 when unset.
  Replaces the earlier Keycloak verifier ([auth direction](docs/AUTH_DIRECTION_2026-12-08.md)).
- SQLite patients, one-account-per-patient links and one-time linking codes stored
  only as hashes (`patients.py`); operator seed script `backend/seed_patient_demo.py`.
- `GET /api/me/patient-record` and `POST /api/me/link` (`patient_routes.py`).
  Doctor routes are unchanged and still need no token.
- Tests: `backend/tests/test_patient_auth.py`, `test_patient_store.py`,
  `test_patient_api.py` (66 pass, mocked signing keys); full backend suite 411 pass.
  Live check fetched Google's real signing certificates and rejected a forged token.
  A real Firebase token test is pending a Firebase project.

Setup, endpoint examples, error codes, seed/test commands and handoff notes:
[backend patient link](docs/backend-patient-link.md).

**10 November clinical layout update:** Clinical draft now has a dedicated sidebar
page with a recording selector, section navigation, compact rows and expandable
editors. Evidence stays stored/validated but is hidden from the page. Reviews links
to the draft instead of embedding it below the transcripts. Saved versions and
separate approval are retained. See [the walkthrough](docs/clinical-review-ui.md).

**9 November clinical review update:** Reviews now includes a separate clinical
draft with evidence, editable grouped fields, immutable saved versions, history
and separate exact-version approval. Existing backend extraction results are
loaded without another model request. Transcript edits mark their drafts stale
and clear current clinical approval. See [clinical review walkthrough](docs/clinical-review-ui.md).
Automated validation passed; browser acceptance is pending because this session's
browser/native UI access is unavailable.

**9 November offline reload correction:** the production build now generates a
complete release-specific offline shell. Use `npm.cmd run build` and restart
`npm.cmd run preview`; reload online and wait for Offline ready before testing
an offline normal reload. Recordings/queue are retained. The user confirmed the
offline reload styling fix; see remaining cases in the [offline guide](docs/offline-capability.md).

**7 November offline update:** completed-draft identity, safe queue restoration,
local queued-audio playback, storage-failure recovery and receipt/reconnect handling
are strengthened. 21 frontend checks and production build pass; actual browser
offline acceptance remains pending. See [offline guide](docs/offline-capability.md).
Development of offline/diarization/extraction precedes the final report.

**22 October update:** optional diarization is available as a separate
**experimental** panel on completed reviews. It runs only on explicit request,
shows its own text/timestamps and supports manual role assignment; preferred
transcripts and normal exports stay independent. See
[setup and live test](docs/experimental-diarization.md). Earlier withdrawal notes
below are historical; this does not claim the earlier accuracy issues are fixed.

**19 October frontend update:** the doctor workspace now uses the supplied ZIP's
navy/blue design, PulsePak logo, locally bundled typography and recorder layout.
It connects recording/upload, source/English editing, versioned approval and
TXT/HTML export to the existing backend. See
[run instructions and acceptance walkthrough](docs/frontend-reference-redesign.md).
Build, rendered-control checks and isolated mocked-provider API flow passed;
visual/browser and real-recording acceptance remain next.

**18 October backend update:** the doctor-workspace API now defaults to OpenAI
whole-recording transcription and English translation, with a persistent local
backend/.env key. Start it with backend/run_main_app.py. See
[backend module 1 setup](docs/backend-openai-step-1.md) and
[current feature scope](docs/api-transcriber-final-scope.md). Older status notes
below describe earlier prototypes. Diarization integration has been withdrawn
after live quality review. Current prototype: continuous source and English.
Versioned review/approval is implemented; restart backend and refresh the frontend
to test it. See [review setup and checks](docs/backend-versioned-review.md).
Saved-revision TXT/HTML exports are now implemented; see
[export setup and checks](docs/backend-versioned-export.md).
Confirmed deletion/manual retention and missing-audio handling are implemented;
see [recording management checks](docs/backend-recording-lifecycle.md).
The local text-only backend implementation is ready for frontend work: reliability
hardening and 87 selected backend checks passed. Final browser/real-recording
acceptance follows the planned frontend changes. See
[backend readiness](docs/backend-reliability-and-readiness.md) and
[frontend API handoff](docs/backend-api-handoff.md).
See the [backend completion plan](docs/backend-completion-plan.md).

PulsePak is a final-year project for recording consultations, producing an editable transcript, and presenting the result for doctor review. The language focus is Urdu, Pakistani Punjabi, and English or mixed medical speech. The doctor will confirm the final report layout, timestamp rules, and other clinical formatting requirements in a later meeting.

**Current phase:** build the application and its default API-backed transcription route. The optional Whisper/Qwen GPU setup is a separate service offering. Offline recording with upload after reconnection is part of the transcriber feature. See the [implementation workflow](implementation/README.md) for the build order and shared data contract.

## Three paths in one application

| Path | Purpose | Current state |
| --- | --- | --- |
| **Main API-backed route** | OpenAI `gpt-4o-transcribe` plus `gpt-4.1-mini` English, called only by the backend. | Whole-recording source/English tested on a user sample; backend review, approval, export and lifecycle implemented. Redesigned frontend awaits final browser/recording acceptance. |
| **Personal/dedicated GPU service** | Optional setup for a doctor or clinic that wants our self-hosted open-model workflow on an approved GPU computer or server. | Whisper large-v3 + conditional Qwen was selected and tested in a manual Colab notebook. Packaging and deployment wait for GPU access. |
| **Offline capture and sync** | Record without internet, then upload and receive results when connected. | IndexedDB completed-draft/UUID queue and production shell caching implemented; browser/offline acceptance pending. |

The local-model option is a separate deployment and support service. It does not block development of the main app. Both processing routes will return the same application result shape so the review screen and exports work consistently.

## User workflow

1. A doctor or health worker records or uploads permitted consultation audio.
2. If disconnected, the app saves the recording locally, marks it pending, and synchronizes it after connectivity returns. Processing begins only after server receipt.
3. The backend creates a job and sends audio through the configured processing route. The main route uses the API-backed provider; an optional dedicated installation uses the Whisper/Qwen worker.
4. The portal displays audio playback, the original transcript, English translation when produced, processing status, and any available timestamps or speaker labels.
5. The doctor reviews, corrects, approves, and exports the result. Raw model output remains separate from corrections.

The result schema allows timestamps and speaker labels but does not invent them. The planned `gpt-4o-transcribe` JSON response is text-oriented; timing and diarization requirements may require a separate step after the doctor confirms the desired report format. [Official OpenAI documentation](https://developers.openai.com/api/reference/cli/resources/audio) lists the supported response formats, and its [speech-to-text guide](https://developers.openai.com/api/docs/guides/speech-to-text) describes the separate speaker-labeling model. English translation for the main route likewise needs a separately chosen and tested step.

## Current build sequence

1. Define the shared recording, job, transcript, translation, review, and export contract.
2. Build the FastAPI application backend and React/TypeScript doctor interface against that contract, using safe fixture results while provider details are settled.
3. Validate the main API route with permitted real audio once account access is ready; add the needed translation and timing steps based on the doctor's format.
4. Add durable offline recording, idempotent upload, recovery after interrupted sync, and clear pending/uploaded/processing states.
5. Finalize the doctor's report and timestamp standard after the meeting.
6. When a university or paid GPU machine is available, package and benchmark the optional Whisper/Qwen service for personal/dedicated installations.

Representative spoken Urdu, Pakistani Punjabi, and mixed-language recordings need human-reviewed transcript and translation references before either route is considered reliable for clinical use. Songs are stress tests, not consultation benchmarks.

## Repository status and layout

```text
backend/transcriber/      Local single-user FastAPI workspace and API adapter prototype
backend/whisper_service/  Portable Whisper service prototype
backend/tests/            Local behavior and notebook tests
frontend/                 React/TypeScript doctor workspace matching supplied design
implementation/           Current product workflow and build plan
docs/                     Setup notes and earlier experiment guides
notebooks/                Manual Colab model experiments
readmeUpdated.md          Model research, live-test findings, and historical decisions
```

The current doctor workspace supports recording/upload/playback, queued offline
uploads, source/English transcription, versioned corrections, approval and exports.
It remains a local prototype without multi-user access control or the combined
Whisper/Qwen report. Earlier Colab and single-user tools remain separate. Check
Git status before relying on the remote repository; local changes may be uncommitted.

## Local prototype setup

Python 3.12.5, Node.js 22.14.0, npm 10.9.2, and Git 2.53.0 were observed on the development machine. The existing Python environment is `backend/.venv`.

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-app.txt
.\backend\.venv\Scripts\python.exe backend\run_app.py
```

Open `http://127.0.0.1:8000` for the single-user local workspace. See [the workspace guide](docs/manual-colab-and-openai.md) for its current limits and [readmeUpdated.md](readmeUpdated.md) for the optional model research. Do not expose the local workspace as a public clinical app.

## Data rules

- Use permitted public or synthetic audio until consent, access control, retention, and deletion rules are agreed.
- Keep API keys and provider credentials on the backend; never put them in browser code or Git.
- Treat every generated transcript and translation as a draft requiring human review.
- Mark offline recordings as pending until the server confirms receipt. Preserve failed uploads for safe retry.
- Keep raw provider output separate from doctor corrections and record which version was approved.
