> **Current scope/status:** [manual Colab speech processing and translation](component-1-current.md). The Modal plan below is historical; it is not the current completion checklist. Component 1 remains in translation-quality validation.

# Component 1: standalone Whisper GPU service

## Current status

The code for the service, a Modal deployment wrapper, and a command-line client are present. Local tests use generated audio and a stub inference engine: they do not establish recognition quality or GPU speed. A real GPU deployment and public-audio smoke test are required before marking Component 1 complete.

No hosted service, account, API token, or cloud resources are created by installing the dependencies. The notebook is not used by this component.

## What this component does

- Runs Whisper large-v3-turbo through faster-whisper on the GPU server.
- Provides authenticated `GET /health` and `POST /transcriptions` endpoints.
- Accepts the audio as a raw binary request body (not multipart).
- Returns Unicode text, language, segment timestamps, and timing metadata.
- Limits the first experiment to 25 MiB and 120 seconds per recording.
- Processes one recording at a time per worker; returns 429 with Retry-After when busy.
- Deletes temporary upload files after success or failure.
- Does not silently fall back to CPU when the GPU fails.

Upload, queueing, and the doctor interface belong to later components. Provider settings currently select Whisper only; the GPT-4o adapter is still planned. Timestamps are not speaker labels. Language hints do not guarantee output script or correct recognition of mixed speech.

## Files

| File | Purpose |
| --- | --- |
| `backend/whisper_service/app.py` | Authentication, upload limits, HTTP endpoints, cleanup |
| `backend/whisper_service/engine.py` | Audio decoding and Whisper inference |
| `backend/whisper_service/settings.py` | Environment configuration |
| `backend/modal_whisper.py` | Modal GPU deployment wrapper |
| `backend/check_whisper.py` | Health check and single-file test client |
| `backend/tests/test_service.py` | Local service tests without a model download |

## Local setup and tests

Run from the repository root. Activation is optional because these commands use the environment's Python directly.

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt
.\backend\.venv\Scripts\python.exe -m pytest -c backend/pytest.ini backend/tests -q
```

The local environment has the CPU-side libraries for testing; CUDA libraries and model weights belong on the GPU host. GPU inference is not started by importing the service. Real transcription loads the model on the first request.

## Modal setup: user account required

Modal is the proposed host, pending confirmation of account access and its allowance. Check the current pricing and billing requirements in your dashboard before deployment. Configure a budget before enabling a public GPU service. A free compute allowance is not unlimited free hosting.

1. Create or sign in to your Modal account and review its billing requirements.
2. Authenticate from your VS Code terminal:

```powershell
.\backend\.venv\Scripts\python.exe -m modal setup
```

3. Generate a random service token locally (do not send it in chat or commit it):

```powershell
.\backend\.venv\Scripts\python.exe -c "import secrets; print(secrets.token_urlsafe(32))"
```

4. Save it in your password manager. In the Modal dashboard, create a secret named `pulsepak-whisper` containing a key named `WHISPER_API_TOKEN` and this token as the value.
5. After checking your allowance/budget, deploy:

```powershell
.\backend\.venv\Scripts\python.exe -m modal deploy backend/modal_whisper.py
```

Deployment builds a CUDA image and downloads the model into that image. The initial build can take several minutes. This operation uses cloud resources; the source code alone is not a deployment.

The wrapper requests one T4 worker at most, with no always-on workers and a 30-second idle scale-down window. CPU, memory, build activity, GPU startup, and idle grace time can still contribute to usage. The API token protects the routes, but the endpoint should be shared only with your team; it is not a public unlimited demo.

## Verify the deployed endpoint

Replace `https://YOUR-SERVICE.modal.run` with the base URL printed by Modal. The client asks for the service token with hidden input if the environment variable is absent.

```powershell
.\backend\.venv\Scripts\python.exe backend/check_whisper.py --url https://YOUR-SERVICE.modal.run
```

A successful health response confirms the authenticated HTTP service. `model_loaded: false` is expected before the first transcription. Health alone does not prove CUDA inference works, although the host can allocate a GPU to answer it.

Start with a permitted 15-30 second Punjabi recording:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_whisper.py --url https://YOUR-SERVICE.modal.run --audio recordings/sample.wav --language pa
```

Use `--language ur` for Urdu or `--language auto` for automatic detection. Results are written below the ignored `outputs/` directory. No API token is saved in the result. Listen and compare the text yourself.

Repeat the same test once while the worker is still warm to compare model-load time. The reported model-load time excludes host provisioning/image startup; measure full client elapsed time as well when evaluating cold starts. Use the Modal dashboard to inspect actual GPU utilization and billed resources.

Modal has a 150-second HTTP window. This component uses short synchronous requests; a long request can produce a redirect or timeout. The client does not automatically follow/retry it, to avoid accidental repeated paid work. Check the dashboard before resubmitting. Durable long-consultation jobs are part of Component 2.

## API contract

Every request requires `Authorization: Bearer <service-token>`.

`POST /transcriptions?language=pa` accepts raw bytes with `Content-Type: application/octet-stream` or an audio MIME type. The server decodes the contents rather than trusting an extension. Allowed language values are `auto`, `pa`, `ur`, and `en`.

Successful responses contain `request_id`, `provider`, `model`, `text`, `language`, `segments`, `audio_seconds`, `timings`, and `runtime`. The future managed API adapter can share the text/metadata shape; provider-specific fields such as timestamps should remain optional there.

| HTTP status | Meaning |
| --- | --- |
| 401 | Missing or incorrect service token |
| 400 | Empty upload or invalid length header |
| 413 | Upload or decoded duration exceeds the experiment limit |
| 415 | Request is not raw audio/binary |
| 422 | Unsupported language value or undecodable audio |
| 429 | Worker is processing another recording |
| 503 | Inference/runtime failure; use request ID to check worker logs |

## Future university hosting

The `whisper_service` package has no Modal imports. On an approved CUDA 12/cuDNN 9 server with compatible NVIDIA drivers, install `backend/requirements-service.txt`, configure the token, and run:

```text
python -m uvicorn whisper_service.app:create_app --factory --app-dir backend --host 127.0.0.1 --port 8000 --workers 1
```

Place the service behind the university's approved HTTPS reverse proxy or VPN. Do not increase Uvicorn worker count on one GPU without measuring memory; each process can load another model. Container packaging and university network setup remain Component 6 work.

`backend/.env.example` lists settings. Copying it alone does not load environment variables: export them, use a process manager, or configure Modal secrets. `WHISPER_MODEL_PATH` can point to a local CTranslate2-converted turbo directory; it must still be the turbo model because response metadata identifies it as such.

## Completion checklist

- [ ] Confirm the temporary hosting account and budget.
- [ ] Deploy successfully to a GPU.
- [ ] Verify authenticated health remotely.
- [ ] Transcribe a permitted public recording remotely and inspect output.
- [ ] Record cold/warm timings and GPU usage.
- [ ] Record dataset source, license, model revision, and runtime versions with the experiment.

## References

- [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
- [Modal web functions](https://modal.com/docs/guide/webhooks)
- [Modal GPU configuration](https://modal.com/docs/guide/gpu)
- [Modal secrets](https://modal.com/docs/guide/secrets)
- [Modal request timeouts](https://modal.com/docs/guide/webhook-timeouts)
