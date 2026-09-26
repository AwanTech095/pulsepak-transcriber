# PulsePak Transcriber

PulsePak Transcriber is an FYP prototype that converts doctor-patient consultation audio into an editable transcript. The initial language focus is Urdu, Pakistani Punjabi, and English medical terminology.

## Current goal

Build a working transcription MVP in small, independently testable components:

1. Upload or record consultation audio.
2. Send the audio to a remotely hosted transcription model.
3. Display the returned transcript with audio playback.
4. Let the doctor review, edit, and download the transcript.

Patient records, clinical summaries, live transcription, and offline synchronization are later phases. They are outside the first MVP.

## Transcription strategy

The application will support interchangeable transcription providers behind one backend interface.

### Primary path: self-hosted Whisper

- Model: Whisper large-v3-turbo.
- Runtime: `faster-whisper` on an NVIDIA GPU.
- Initial hosting: a temporary serverless or hosted GPU service.
- Preferred long-term prototype hosting: the university GPU server, subject to permission and network availability.
- The Whisper service will expose an authenticated API that receives audio and returns a transcript.

Modal is the first serverless GPU candidate because it supports persistent web endpoints and currently includes monthly compute credits on its Starter plan. Hugging Face ZeroGPU is an experiment/demo alternative, but its queues, daily quota, and Gradio-only requirement make it less suitable as the main backend. The final temporary host will be selected after account access, billing requirements, cold-start time, and audio processing speed are checked.

### Comparison path: managed OpenAI API

- Model: `gpt-4o-transcribe`.
- The application backend will call the OpenAI Audio Transcriptions API.
- The API key will remain on the backend and will never be included in frontend code or committed to Git.
- This path will allow us to compare accuracy, latency, correction effort, and cost against self-hosted Whisper.

The OpenAI integration is a later component. The first implementation target is the self-hosted Whisper service.

## Planned architecture

```text
Doctor's browser
      |
      | uploads recorded audio
      v
PulsePak backend
      |
      | selects configured transcription provider
      v
+-----------------------------+
| Whisper GPU service         |
| OR gpt-4o-transcribe API    |
+-----------------------------+
      |
      | transcript + metadata
      v
Doctor reviews, edits and exports transcript
```

The browser will never call a paid provider or GPU service using a secret credential directly. The PulsePak backend will control authentication, validation, provider selection, errors, and result formatting.

## MVP scope

- Upload a supported audio recording.
- Validate file type, size, and duration.
- Submit a transcription job without blocking the browser.
- Show queued, processing, completed, and failed states.
- Transcribe with Whisper large-v3-turbo on a remote GPU.
- Display the transcript beside audio playback.
- Edit and download the corrected transcript.
- Retain the raw model output separately from the doctor's corrections.
- Configure the transcription provider through backend settings.

## Development roadmap

### Component 0 — Project definition

- [x] Create the private GitHub repository.
- [x] Create the initial project directories and Python environment.
- [x] Define the MVP, architecture, and development sequence.

### Component 1 — Whisper GPU service

- [ ] Select the temporary GPU host.
- [ ] Deploy `faster-whisper` with Whisper large-v3-turbo.
- [ ] Create authenticated health and transcription endpoints.
- [ ] Accept one audio file and return normalized transcript JSON.
- [ ] Measure cold-start time, transcription time, and GPU usage.

### Component 2 — Application backend

- [ ] Create the FastAPI application.
- [ ] Add audio validation and temporary storage.
- [ ] Create asynchronous transcription jobs and status endpoints.
- [ ] Add a provider interface for Whisper and OpenAI.
- [ ] Store raw and corrected transcript versions.

### Component 3 — Doctor web interface

- [ ] Create the React and TypeScript application.
- [ ] Add audio upload and processing status.
- [ ] Add audio playback and editable transcript view.
- [ ] Add transcript download.

### Component 4 — OpenAI comparison provider

- [ ] Add the `gpt-4o-transcribe` backend adapter.
- [ ] Store credentials securely in environment variables.
- [ ] Return the same normalized result format as Whisper.
- [ ] Compare both providers on the same permitted recordings.

### Component 5 — Evaluation

- [ ] Prepare permitted Urdu, Punjabi, and mixed-language samples.
- [ ] Record dataset source and license information.
- [ ] Measure transcription errors, medical-term errors, latency, and correction time.
- [ ] Select the default provider using recorded evidence.

### Component 6 — University GPU migration

- [ ] Confirm the GPU model, VRAM, operating system, and administrator access.
- [ ] Confirm permission for long-running services and external network access.
- [ ] Deploy the same containerized Whisper service on the university server.
- [ ] Secure access through HTTPS, authentication, and approved network rules.

### Component 7 — Doctor pilot

- [ ] Add user authentication and access control.
- [ ] Define consent, retention, and deletion rules for consultation audio.
- [ ] Deploy the application for supervised doctor testing.
- [ ] Collect feedback and measure time saved during transcript correction.

## Planned technology stack

| Area | Planned technology |
| --- | --- |
| Web interface | React, TypeScript, Vite |
| Application backend | Python, FastAPI |
| Open-model transcription | Whisper large-v3-turbo with `faster-whisper` |
| Managed transcription | OpenAI `gpt-4o-transcribe` |
| Development database | SQLite initially |
| Pilot database | PostgreSQL |
| Audio processing | PyAV/FFmpeg as required |
| Packaging and deployment | Docker |
| Source control | Git and GitHub |

These are planned choices. Dependencies will be added only when their component is implemented.

## Repository layout

```text
pulsepak-transcriber/
├── backend/       # Application API and transcription provider adapters
├── frontend/      # Doctor-facing browser application
├── docs/          # Setup notes and architecture decisions
└── notebooks/     # Optional model experiments; not the production backend
```

## Local development setup

Verified development tools:

- Python 3.12.5
- Node.js 22.14.0
- npm 10.9.2
- Git 2.53.0

Create the Python environment if it does not already exist:

```powershell
python -m venv backend/.venv
```

Run its Python directly:

```powershell
.\backend\.venv\Scripts\python.exe --version
```

Application dependencies have not been installed yet.

## Security and data rules

- Never commit API keys, tokens, patient audio, or transcripts.
- Use only permitted public data until patient consent and storage rules are established.
- Authenticate every transcription endpoint.
- Encrypt traffic with HTTPS when services are accessed over a network.
- Keep uploaded audio only for the period required by the agreed retention policy.
- Do not treat an automatically generated transcript as an approved clinical record.

## Documentation references

- [Whisper repository](https://github.com/openai/whisper)
- [faster-whisper repository](https://github.com/SYSTRAN/faster-whisper)
- [OpenAI GPT-4o Transcribe documentation](https://developers.openai.com/api/docs/models/gpt-4o-transcribe)
- [Modal pricing](https://modal.com/pricing)
- [Modal web functions](https://modal.com/docs/guide/webhooks)
- [Hugging Face ZeroGPU](https://huggingface.co/docs/hub/spaces-zerogpu)

## Current next step

Implement **Component 1: Whisper GPU service**, beginning with selecting and verifying the temporary GPU hosting account. No application frontend or OpenAI API integration will be built until the Whisper endpoint works independently.
