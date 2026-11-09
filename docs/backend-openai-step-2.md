# Backend module 2: anonymous speaker intervals

**22 October update:** separately reintroduced for the advisor's experimental
demo, with different storage/API/UI and manual roles. Use
[the current experimental guide](experimental-diarization.md), not the historical
commands below. Preferred transcripts remain independent; old live failure is
not claimed resolved.

**WITHDRAWN 18 October 2026:** user asked to undo this module after the live
response missed speaker changes. Endpoint, worker, helper, client and module
tests are removed. Commands below are historical and will not run. Do not use
them or reintegrate without a new decision. Saved evidence/research is retained.
See [active backend plan](backend-completion-plan.md).

18 October 2026. User chose to continue with the current API setup for the
prototype and discuss alternatives with the instructor later. This module adds
speaker intervals only. The following module will attach the existing preferred
source and English text. No frontend changes or automatic doctor/patient roles.

## Run on the existing accepted job

From the repository root, stop the old backend with Ctrl+C and restart:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

In a second terminal, run:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_diarization.py --job cbd6c2ea-cf25-47c6-b0ef-df0d9b7061a4
```

This is the previously accepted source/English job, not a fresh upload. Its audio
must still exist in backend storage. One speaker-detection API request is billed
using the existing backend key. Completed and running speaker stages are reused;
transcription and translation are not repeated. Other completed unapproved OpenAI
jobs can be selected by their ID. Approved jobs are blocked for this new stage.

If the connection fails or the client times out, inspect the same job safely:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_diarization.py --job cbd6c2ea-cf25-47c6-b0ef-df0d9b7061a4 --poll-only
```

A failed stage requires explicit retry after inspecting the error/evidence:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_diarization.py --job cbd6c2ea-cf25-47c6-b0ef-df0d9b7061a4 --retry
```

Retry can incur another speaker-request charge. Poll-only never starts a request.

## Results and implementation

The client prints a new folder under `outputs/backend-diarization` containing
`job.json`, unchanged source/English TXT, `diarization-evidence.json` (raw response,
request ID, settings and usage) and, on success, `speaker-intervals.json`.

`POST /api/jobs/{id}/diarize` queues the optional stage. `GET /api/jobs/{id}`
includes `diarization.status` (queued/processing/completed/failed), a separate
speaker error and `result.speaker_segments`. Each interval has a stable ID for
this response, original provider index, anonymous speaker, start/end, rough text
anchor, overlap flag and pending review marker. Rough text is evidence for later
matching; it does not replace either preferred transcript. `speaker_turns` stays
empty until alignment is implemented. IDs are not guaranteed stable across a
new provider response after a failed attempt.

The stage uses `gpt-4o-transcribe-diarize`, `diarized_json`, automatic chunking and
automatic language detection. No transcription prompt is sent. Original upload
filename is preserved. Official API reference:
https://developers.openai.com/api/docs/guides/speech-to-text

Validate bounds/finite numbers/speaker fields; keep raw provider evidence before
validating intervals. Reject invalid bounds rather than silently clipping them.
Retain overlapping intervals and flag them. Speaker labels do not identify
clinical roles. No assumption of exactly two speakers or alternating turns.

The stage verifies the stored audio hash, preserves provider originals and user
edits, and saves speaker evidence separately. Main text remains available if this
stage fails. Concurrent text edits are retained; approval is blocked while the
speaker request is pending. Restart marks unfinished speaker processing failed,
without resubmitting it. The local prototype still uses its existing single worker.

## Validation and next boundary

42 selected offline checks passed (speaker module, prior main OpenAI/main app,
standalone diarization requests and backend test client). Requests were mocked;
no paid request was made by the assistant. Existing prompt/request parity checks
still pass. Live speaker output and boundary quality remain to be reviewed.

After the live result is accepted, implement exact-text assignment as a separate
module. Review UI, speaker role mapping and editable timing remain subsequent
work. Local candidate plan remains at
[local-speaker-diarization-test-plan.md](local-speaker-diarization-test-plan.md).
