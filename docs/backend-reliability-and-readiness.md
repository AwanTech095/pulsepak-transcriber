# Backend reliability and readiness

18 October 2026. User authorized the remaining backend work and requested that
frontend changes and a new recording evaluation follow afterward. Implementation
is complete for the agreed local, completed-recording text-only prototype.
Combined browser/real-recording acceptance remains after frontend changes.

## Reliability changes

- Uploads are staged in private temporary files, flushed to disk and decoded
  before publishing UUID audio and saving the job. At most two decoders run at
  once; the API worker pool processes one transcription job at a time.
- Commit rechecks recording ID/hash under a lock. Identical concurrent requests
  reuse one job; different audio under the same ID conflicts. A rejected upload
  cannot overwrite/delete another request's committed file.
- If storage failed after publishing audio but before saving metadata, syncing
  identical validated bytes with the same ID can finish intake. A different
  orphan file is preserved and conflicts; it is not silently overwritten.
- Partial/disconnected, empty, invalid, oversized and over-duration uploads do
  not start a provider job. Private temporary files are removed after validation;
  cleanup failures appear in config storage_warnings and retry on restart.
- An OS lock ensures only one backend owns this recording folder. Recovery starts
  only after obtaining ownership; a second backend cannot mark the first one's
  active jobs failed. The lock is released when the process exits, including an
  abnormal stop. The small .backend.lock file may remain; do not delete it to
  bypass an active owner.
- Each processing attempt persists its number, status, stage, start/end times,
  elapsed time, safe error and available provider status code. Attempts describe
  backend processing runs, not a promise that every run makes two paid requests.
- Source checkpoints, translation errors and successful stage reuse remain.
  Restart marks unfinished work failed/interrupted without automatic resubmission.
  Explicit retry can reuse a matching saved source or complete translation.
- Worker verifies the stored audio hash before inference. Missing/changed audio
  never triggers a provider request. Queue submission during shutdown fails
  visibly while retaining audio for a manual retry.
- Existing revisions, exact-version approval, saved-revision exports, explicit
  deletion and deleted-ID replay protection remain covered by regression checks.

No model, prompt, inference settings, API key configuration or frontend source was
changed in this milestone. In particular, accepted mixed-script transcription and
English prompts remain pinned by existing request tests. Diarization is deferred.

## Validation evidence

87 selected backend tests passed, including 19 new reliability checks. They cover
concurrent identical/conflicting/invalid intake, manual retry races, two-backend
ownership, lock release after a real test interpreter terminates, saved-checkpoint
restart, changed audio, storage/scheduling failures, temporary-file recovery,
request timeout and upload limits.

The 10-minute test uses actual encoded synthetic silence (19.2 MB) and the real
decoder/storage/API routes with mocked OpenAI responses. It exercises source,
English, revisions, approval, TXT/HTML export, restart persistence and deletion
with exactly two mocked inference requests. It does not measure speech accuracy,
live API latency, billing, speaker identification or medical translation quality.

Interrupted-job recovery was tested from persisted checkpoint states; the separate
OS lock test terminates an isolated helper process. No real recording, real API
key or production data was used/deleted. Existing Starlette/httpx test deprecation
warning remains. Frontend build was not repeated because frontend files were not
changed in this backend-only milestone; its preceding build passed.

Reproduce from repository root (no OpenAI key/API billing needed):

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_backend_reliability.py backend/tests/test_recording_lifecycle.py backend/tests/test_versioned_export.py backend/tests/test_versioned_review.py backend/tests/test_main_app.py backend/tests/test_main_openai.py backend/tests/test_backend_check.py backend/tests/test_openai_prompted_smoke.py -q
```

## Local start and handoff

Stop the previous backend with Ctrl+C before starting this version:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

Use http://127.0.0.1:8001/api/config for configuration and
http://127.0.0.1:8001/docs for the executable API schema. Backend .env continues
to load the stored key once; no key belongs in frontend code or chat.
Frontend contract is summarized in [backend-api-handoff.md](backend-api-handoff.md).

Next steps: user supplies frontend requirements; adapt the existing interface;
then run the chosen real recording through processing, review, version approval,
exports and appropriate lifecycle checks. No fresh paid recording test was started
in this milestone. Lifecycle browser checks have not been separately confirmed by
the user; include them in the combined walkthrough using disposable test data.

## Practical boundary

Local prototype implementation readiness is not production/report-wide acceptance.
Supported limits remain 25 MB uploaded file, one-hour decode ceiling and 30,000
source characters for English translation, with safe rejection of incomplete
translation. These are code limits, not measured support for all clinical audio.
Long recordings may exceed text/output limits and retain source pending retry or
review; automatic batching is not implemented.

One backend/one transcription worker is the supported execution mode. Public
hosting, shared authentication/clinical sign-off, independent workers, PostgreSQL,
backup/restore operations, multi-user load targets and integrated retention remain
later deployment/report work. Browser offline capture/reopen/reconnect and final
frontend usability need the combined test. Live prompts, FHIR/extraction and local
Whisper remain deferred as previously agreed.
