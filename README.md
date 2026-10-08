# PulsePak Transcriber

**Local-model development branch:** `feature/local-whisper`. Start with
[the branch context README](README_LOCAL_WHISPER.md), then
[the GPU PC setup and testing guide](docs/local-gpu.md). It includes a standalone
turbo/large-v3 benchmark, the finalized Colab notebook plus a local GPU adaptation,
and an independent Whisper service on port 8002. API/Gemini development stays on
`main`. The older roadmap below predates the working React/Gemini prototype;
see `readmeUpdated.md` for that implementation's current status.

PulsePak is a final-year project for recording consultations, producing an editable transcript, and presenting the result for doctor review. The language focus is Urdu, Pakistani Punjabi, and English or mixed medical speech. The doctor will confirm the final report layout, timestamp rules, and other clinical formatting requirements in a later meeting.

**Current phase:** build the application and its default API-backed transcription route. The optional Whisper/Qwen GPU setup is a separate service offering. Offline recording with upload after reconnection is part of the transcriber feature. See the [implementation workflow](implementation/README.md) for the build order and shared data contract.

## Three paths in one application

| Path | Purpose | Current state |
| --- | --- | --- |
| **Main API-backed route** | Default processing for the doctor portal. The existing planned provider is OpenAI `gpt-4o-transcribe`, called only by our backend. | A local adapter and mocked tests exist; live API access, billing, and quality have not been verified. |
| **Personal/dedicated GPU service** | Optional setup for a doctor or clinic that wants our self-hosted open-model workflow on an approved GPU computer or server. | Whisper large-v3 + conditional Qwen was selected and tested in a manual Colab notebook. Packaging and deployment wait for GPU access. |
| **Offline capture and sync** | Let health workers record without internet, then upload safely and receive results when connected. | Planned; no offline queue or sync implementation exists yet. |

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
frontend/                 Placeholder; React/TypeScript app not started
implementation/           Current product workflow and build plan
docs/                     Setup notes and earlier experiment guides
notebooks/                Manual Colab model experiments
readmeUpdated.md          Model research, live-test findings, and historical decisions
```

The existing local workspace supports upload/playback, SQLite jobs, Colab result import, corrections, and downloads. It is not a multi-user doctor portal; it does not support offline sync or the combined Whisper/Qwen report. The `gpt-4o-transcribe` adapter has mocked tests but has not made a live paid request in this project. The expanded implementation and notebooks may still be untracked local files; check Git status before relying on the remote repository.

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
