# Backend module 1: whole-recording source and English

Latest integration parity change: OpenAI multipart upload now uses the original
job filename while audio stays stored under its UUID. Restart backend before
testing this change on a new job; metadata upload_filename records the transmitted
name. This is a controlled investigation change, not a proven recognition fix.

## Corrected-prompt retest verified

Run 20261018T131900Z-d531c768 completed in 16.023 seconds for the same 56.68-second
audio. Both source and English prompts exactly match accepted standalone artifacts;
source prompt hash is dee2ad8b..., and ASR input text-token count 399 matches that
reference request. Raw responses, saved texts, source-input hash and read-only
SQLite job verification pass. Both transcripts have 18 paragraphs; age and
admission question are correct, and stay at home replaces householder.

Quality is still not identical to the reviewed reference: source details is
misheard, some Punjabi wording/spelling differs, and English shortens Muridke
to Mureed. Preserve these as review corrections, not silently fixed raw output.
No new agent audio listening or paid request during analysis. Saved this run's
verification.json; pipeline/configuration success does not mean clinical approval.
The earlier retest-pending statements below describe the preceding audit stage.

## Prompt parity correction: retest required

User challenged quality differences against accepted standalone output. Audit
confirmed the first backend run used transcription prompt hash 0dda387c...
(earlier restored original), while the successful source run
20261016T213504Z-1100f7ad used dee2ad8b... . Restored the EXACT prompt.txt from that
successful source run into backend/prompts/urdu_punjabi_transcription.txt. The
translation prompt already matched the accepted translation run; its input text
had changed because ASR changed. Both translation responses used the same model
snapshot. Do not explain this regression away as randomness or claim request
parity before checking evidence.

backend/prompts/validated_reference.json records full reference hashes and run
IDs. Regression checks verify the prompt bytes in the actual multipart request
and the translation system prompt/temperature. The first backend sample proved
processing/persistence, but matching-reference configuration and quality need a
new live recording test after this correction. No stored transcript was rewritten
and no paid retry was made during diagnosis. Old run prompt-audit.json records
the mismatch.

## Live backend sample verified

User ran the local client successfully. Verified run
outputs/backend-openai/20261018T123000Z-34fa63c3, job
e678f097-6651-4a8a-aea3-ca84158277f1: 56.68-second audio processed in 10.564 seconds,
both stages completed, needs_review, no error. Original audio hash, saved prompts,
raw provider responses, returned text files and SQLite job snapshot match.
Saved verification.json in that run. No new paid requests during verification.
Compared text against the previously reviewed reference, not a new audio listen:
age/location/occupation question/admission question are correct in English.
Source still mishears details, and English householder is less faithful than
stay at home. These are review items; source formatting is one paragraph pending
the speaker/turn module. No clinical approval or diarization completion claimed.
Earlier pending-test instructions below remain reproducible setup history.

The existing FastAPI doctor-workspace app now defaults to gpt-4o-transcribe with
the exact saved successful-run prompt, then gpt-4.1-mini with our tested English prompt.
No diarization, text-to-turn assignment or frontend work in this module.

## Enter the key once

Open backend/.env locally and set this line:

```dotenv
OPENAI_API_KEY=your_actual_api_key
```

The file has been prepared if it did not already exist; existing files were not
overwritten. Put the real key in .env, not .env.example or chat. Git ignores .env.
Use a plain single-line value, optionally enclosed in matching quotes. A process
OPENAI_API_KEY takes precedence if already set. Only this key is loaded from the
file; Whisper/Gemini settings are not silently changed. No new dependency needed.

The backend loads this file on every startup; no repeated key prompt. Restart
after changing the key. The key is never returned by /api/config or stored in job
results. It is not put in browser code. No endpoint accepts a browser-supplied key.

## Start and check configuration

From pulsepak-transcriber:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

Open http://127.0.0.1:8001/api/config . Expect provider openai, model
gpt-4o-transcribe, translation_model gpt-4.1-mini and configured true. This only
checks that a key is loaded; it does NOT verify account access or spend quota.
The server binds to loopback. Use one backend process with the local SQLite store.

Existing endpoints remain:

- POST /api/recordings/{UUID}?filename=clip.wav&language=ur uploads raw audio bytes
  with Content-Type application/octet-stream. A configured new recording is
  processed automatically and uses API billing: one audio and one text request.
- GET /api/jobs/{UUID} reports status, processing_stage and saved results.
- POST /api/jobs/{UUID}/process explicitly retries a failed/waiting job.
- Existing audio, review and TXT export endpoints keep their previous shapes.

No live paid request has been made for this backend module by the agent.
User has confirmed configured true in the browser. Agent execution could not
connect to that local server, including an outside-sandbox read-only check, so
live recording verification remains pending. To test from a SECOND terminal
while the first keeps the backend running:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_openai.py --audio "C:\Users\User\Downloads\dummy-rec1_wqgtgom3.wav"
```

This client reads no API key; it calls only localhost:8001. It checks backend
configuration, uploads one recording, polls job state and saves job.json,
source-transcript.txt and english-transcript.txt under outputs/backend-openai.
Processing a new recording uses billing: one audio plus one translation request.
If it times out, use --resume with the printed test folder to poll the same job,
without reuploading or automatically retrying processing. An uncertain upload
also retains its recording UUID locally; inspect/poll before any fresh upload.
Two mocked client checks passed: resume only polls; missing config never uploads.

When testing the module, use one new recording; wait for needs_review and inspect
result.original_text and result.english_text. Source/English quality is still
human-reviewed. Automatic language detection matches the tested standalone
configuration; the selected language is recorded but not forced on the provider.
Existing 25 MB/one-hour intake limits apply. Translation above 30,000 source
characters stops explicitly while retaining source; long-recording batching is
not implemented in this step.

## Persistence and failure handling

Jobs still use data/main_app/jobs.sqlite3 and local audio. Provider outputs keep
original responses, exact prompts, hashes, request IDs/usage/timing where supplied,
separate from edited text. Completed transcription is checkpointed BEFORE the
translation call. Translation failure leaves the source saved, with job failed
and processing_stage translating. Manual retry reuses source if audio, model,
prompt and saved evidence match; it does not upload/transcribe that audio again.
Valid cached translation can also be reused after interrupted final processing.
Incomplete/refused output is not accepted as English. Source-only failed jobs are
not marked approved or finished. No automatic request retries or model fallback.
A timeout may have been billed; manual retry can repeat the uncertain stage.

## Verification and scope

38 focused checks passed (new backend OpenAI integration, existing main-app
behavior and the tested source/English request wrappers). Git confirms backend/.env
is ignored and untracked; whitespace diff checks passed.

Mocked API tests cover request model/prompt behavior, stored source/English,
duplicate upload, preserved provider originals, review/export compatibility,
failure-safe source storage, restart/manual translation retry without another
audio request, HTTP error redaction, raw truncated responses, changed audio cache
invalidation, completed-stage reuse and persistent key loading with environment
precedence. Live backend account/quality test remains to be run locally.

Frontend was deliberately not changed: its old Gemini badge is stale and will be
updated in the UI milestone. Use backend configuration/job data for this module.
Versioned approval, full recovery/lifecycle work, speakers/times and frontend
integration remain next milestones; existing approval is still the old baseline.
