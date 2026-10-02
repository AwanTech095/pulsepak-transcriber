# Transcriber implementation plan

Updated: 27 September 2026. This is the current implementation workflow agreed after the instructor discussion. The experimental model history and Colab results remain in [readmeUpdated.md](../readmeUpdated.md).

## Product shape

The doctor-facing application has one recording, job, review, and export workflow. It supports two processing services and one offline capture path:

| Path | Role | Decision/status |
| --- | --- | --- |
| Main API processing | Default route for the application. The existing planned adapter uses `gpt-4o-transcribe` through our backend. | Build around this route now; live account/billing and real-audio behavior remain unverified. |
| Personal/dedicated GPU setup | Optional service for a doctor, clinic, or institution that wants the open-model stack on an approved GPU computer or dedicated server. Whisper large-v3 generates original text and attempts English; Qwen checks and conditionally translates. | Manual Colab research prototype finished. Packaging, installation, hardware sizing, support, and deployment wait for GPU access/confirmation. |
| Offline recording and later sync | Health workers capture consultations when disconnected. The recording uploads once connectivity returns and then follows the main processing workflow. | Planned application feature; recording, durable local storage, sync, and recovery are not implemented. |

The personal setup is a separate offered deployment/service, not the required compute path for every doctor. If its GPU is on the doctor's own machine, inference can stay there; if it is a dedicated remote GPU, the clinic client connects to that service. In both cases the application consumes the same normalized job/result contract.

## End-to-end workflow

```mermaid
flowchart LR
    A[Doctor or health worker records or uploads audio] --> B{Connected?}
    B -->|Yes| C[Authenticated app backend]
    B -->|No| D[Local pending recordings]
    D -->|Reconnect and sync| C
    C --> E[Recording and job store]
    E --> F{Deployment route}
    F -->|Default| G[Main API transcription adapter]
    F -->|Optional personal setup| H[Whisper plus conditional Qwen worker]
    G --> I[Normalized result and review state]
    H --> I
    I --> J[Doctor reviews audio and text]
    J --> K[Save corrections and export]
```

Recording sync and transcription are separate states. A successful upload means the server has safely received the recording; it does not mean the transcript is ready. The portal shows `pending_on_device`, `syncing`, `uploaded`, `queued`, `processing`, `needs_review`, `approved`, or `failed` as appropriate. Exact display labels can change during UI work.

## Shared data contract to build first

Each recording/job needs a stable UUID, owner/clinic identity, capture time, duration, format, size, content checksum, upload/sync state, processing route, and server receipt time. Provider results should preserve:

- original-language transcript and language hint/detection;
- English translation **when a separate translation step actually produces one**;
- optional segments with `start_seconds`, `end_seconds`, and optional speaker label;
- raw provider response, model/version, processing timings, errors, and review flags;
- doctor's corrected transcript/translation as separate revisions, with approval state;
- export template/version and a link back to the source recording.

The schema allows absent segments and speaker labels. Do not invent timestamps or speaker identities. The planned `gpt-4o-transcribe` API returns ordinary JSON transcription text; its `json` format does not supply the timed segments required for a timestamped doctor report. A later timing/diarization step may be needed once the doctor specifies the format. The [official OpenAI audio reference](https://developers.openai.com/api/reference/cli/resources/audio) documents the supported response formats; the [speech-to-text guide](https://developers.openai.com/api/docs/guides/speech-to-text) describes the separate diarization option. The main route's English translation stage also needs its own provider decision and validation; transcription alone does not establish a translation.

Keep output formatting separate from provider adapters so the doctor's later requirements can change templates without replacing the audio/job pipeline. Ask the doctor about timestamp granularity, speaker labels, language layout, headings, corrections, and export format at the planned meeting. Until then, build a neutral transcript review interface with optional timing fields.

## Offline recording and synchronization

1. The user signs in while connected and opens an installed/cached application. Offline use must be tested on the target device and browser before relying on it.
2. The app records audio locally, assigns a client UUID, saves the complete blob and metadata in durable device storage, and clearly shows that it is **pending upload**. Do not label it submitted before server acknowledgement.
3. On reconnection or an explicit Sync action, the app uploads with the same UUID and checksum. The backend treats repeated attempts idempotently and returns the existing server job after an interrupted acknowledgement. Larger recordings may require resumable upload after limits are specified.
4. The app marks the item uploaded only after the server confirms receipt and checksum. It then polls or fetches job status; processing can finish later. Keep the local copy until receipt is verified and the agreed deletion policy allows removal.
5. If upload fails, retain the local recording, show the error, and retry safely. If processing fails after upload, keep the server job and allow a controlled retry without silently creating a second paid API request.

Recording while disconnected is the promised offline capability. Transcription and portal updates occur after synchronization unless a separate on-device inference design is approved. Device storage, consent, access control, loss/theft handling, and retention rules must be settled before real patient audio is used.

## Build order from the current repository

1. **Foundation now:** define the shared recording/job/result schema and migrations. Extend the existing FastAPI prototype or replace its single-user store with app-grade auth and database boundaries. Keep provider secrets on the server.
2. **Doctor app now:** build the React/TypeScript interface for recording/upload, job status, audio playback, original transcript, English translation when available, corrections, and export. Use fixture results while provider output is being finalized. `frontend/` currently contains only a placeholder.
3. **Main API route:** adapt the existing `backend/transcriber/providers.py` `gpt-4o-transcribe` client to the shared job contract and validate it with a live permitted recording when API access is ready. Choose and test the separate English-translation/timing stages according to the doctor's format.
4. **Offline queue:** add durable local capture and idempotent synchronization. Test reconnect, app restart, duplicate upload, interrupted upload, and limited device storage.
5. **Doctor format decision:** after the doctor meeting, lock the report layout, timestamp/speaker requirements, review sign-off, and exports; update the flexible UI/schema rather than rebuilding the provider pipeline.
6. **Optional personal GPU service:** when university or paid GPU access is confirmed, package the Whisper/Qwen pipeline as a worker/service, benchmark spoken consultation samples and memory, secure it, and offer installation/support separately. Colab notebooks remain experiments, not the deployable service.

## Current repository baseline

- `backend/transcriber/` has a local single-user FastAPI/browser workspace, SQLite jobs, audio upload/playback, result import, corrections, and downloads. It is not authenticated for multi-user clinical use and its importer does not understand the combined Whisper/Qwen report.
- `backend/transcriber/providers.py` contains a server-side `gpt-4o-transcribe` adapter with mocked tests. No paid/live API call has been validated here.
- `backend/whisper_service/` and `notebooks/pipeline_colab.ipynb` support the optional open-model path at prototype level; no dedicated GPU service is deployed.
- `frontend/` has no React app yet. Offline recording and synchronization are unimplemented.
