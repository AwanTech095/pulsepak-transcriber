# GPU PC as the initial Whisper API host

Updated: 2026-10-09. Branch: `feature/local-whisper`.

## Intended arrangement

If the lab GPU PC is allowed to run continuously and can be reached reliably, it can host the model for doctor PCs that have only CPUs:

```text
Doctor browser -> application backend -> protected network/API -> GPU PC -> Whisper on RTX A4000
                                                     returns transcript + segments
```

The application backend, rather than browser JavaScript, should hold the GPU service token and upload audio. A doctor PC does not need a GPU when transcription runs on the host. A recording still needs a network path to the GPU PC; queue and retry behavior are application work for disconnected periods.

## What works on this PC

- `backend/run_whisper_service.py` starts an authenticated FastAPI/Uvicorn service on `127.0.0.1:8002` with one worker. It uses faster-whisper/CTranslate2 on CUDA `float16`, loads model weights on the first transcription request, then retains the model in GPU memory.
- `GET /health` reports configuration and whether the model is loaded. `POST /transcriptions?language=ur` accepts a raw binary audio body with `Authorization: Bearer <token>` and returns text, segments, language and timings. The service allows one inference request at a time; concurrent transcription returns HTTP 429. Current launcher limits are 25 MiB upload and 3,600 seconds of audio.
- A real local HTTP test on 2026-10-09 returned HTTP 200 for both a synthetic clip and `recordings/Consultation rec1.m4a` (445.48 seconds). The second, warm request took 13.788 seconds end to end, including 13.199 seconds of transcription. These are single-request pilot measurements, not uptime or concurrency guarantees. Test results are ignored under `outputs/service-smoke/`.
- The temporary test server was stopped after verification. No persistent service or externally reachable API is currently running.

## Work required before doctor PCs call it

1. Confirm lab permission, 24/7 power, sleep/reboot behavior, network reachability and who may send consultation recordings to this PC.
2. Choose a protected connection from the application backend to the GPU PC. For a private network, use an approved VPN or equivalent private tunnel. For an internet-facing endpoint, place authenticated HTTPS in front of the loopback service. Do not expose the current plain-HTTP port or bearer token directly over the internet. [Uvicorn supports deployment behind a proxy](https://www.uvicorn.org/deployment/), and an [HTTPS reverse proxy such as Caddy](https://caddyserver.com/docs/quick-starts/reverse-proxy) can forward to `127.0.0.1:8002`.
3. Add persistent Windows startup, restart after failure/reboot, service credentials, model-cache location and health monitoring. Keep one GPU worker unless GPU capacity and concurrency are deliberately tested.
4. Add a local-Whisper provider adapter to the application backend. Map the response into the same job/review schema as the API route, keep token server-side, set an appropriate timeout, and handle HTTP 429/503 and interrupted requests without silently duplicating work.
5. Decide the English translation stage separately. The current HTTP service returns original transcription only; large-v3 direct English translation and the Whisper/Qwen workflow have been tested as separate benchmark/notebook paths.
6. Validate accuracy with human-reviewed Urdu, Punjabi and mixed consultation references before using results as clinical text. All output remains a doctor-reviewed draft.

The connection choice depends on where the application backend runs: on this PC, on the same clinic/lab network, or on another network/cloud. This is the next deployment decision.
