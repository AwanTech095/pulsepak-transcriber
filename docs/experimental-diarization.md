# Experimental diarization for the midterm prototype

**23 October presentation update:** user requested neutral UI wording: the panel
is now titled Speaker detection, with no Experimental badge, model details or
workflow/disclaimer captions. Its download is Download speaker JSON. References
to the earlier displayed labels below are historical. Service/data isolation,
manual roles and the known accuracy limitations remain unchanged; this wording
change is not a successful live quality test.

22 October 2026: user reports advisor wants the attempted diarization service
available for demonstration despite the known quality issues. This explicitly
supersedes the 18 October withdrawal for a **separate experimental result**.
It does not establish that the earlier missed/shifted turns are fixed.

## Run a test

1. Restart the backend with `backend/run_main_app.py` using the existing venv.
   Keep the API key in backend/.env. Start the frontend with `npm.cmd run dev`
   inside frontend; refresh its browser page.
2. Open an existing completed recording in Reviews. Its original/English text
   does not need retranscription. Approved recordings are supported too.
3. Below the normal editor/export controls find **Speaker detection — Experimental**.
4. Click **Run speaker detection** once. It sends the stored audio to OpenAI and
   bills an additional diarization request on the configured backend account.
   Nothing runs automatically when uploading, opening a review or refreshing.
5. Inspect detected speakers and interval count; press each **Play start–end**
   button. Listen for missing/extra speakers, shifted boundaries, missed words
   and incorrect speaker changes. The interval player stops approximately at
   its end using browser playback events; that is not sample-accurate clipping.
6. Assign Doctor/Patient only after listening. Roles are explicitly **assigned
   by you**, not inferred from voice or the fact that one speaker talks first.
   More than two speakers are supported; use Other/Unassigned as appropriate.
   We do not assume every voice other than a doctor is a patient.
7. Download **experimental JSON** for analysis: run/status, raw response,
   metadata, segments, manual roles, timings and any earlier failed attempts.
   Normal transcript TXT/HTML exports remain unchanged and exclude this result.
8. Refresh/reopen to check persisted results and roles. A completed run is reused;
   repeated Run requests do not make another charge. Failed runs require explicit
   Retry; a timeout may have been billed even if no response was received.

An unsuccessful experiment must be presented as such. A valid JSON response or
passing automated tests does not establish accurate diarization on a recording.
One detected voice is allowed and visibly flagged; do not present it as proof
that the audio contained only one person.

## Workflow and isolation

Existing stored audio -> gpt-4o-transcribe-diarize -> diarized_json -> validated
anonymous intervals/model text -> experimental panel -> listening/manual roles.

The request uses automatic chunking and automatic language detection. It sends
no prompt and uses the original upload filename. The diarization model does not
support the main transcription prompt; its script/wording can differ. Official
[OpenAI transcription API reference](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create)
documents diarized_json, automatic chunking and the lack of prompt support.

Source/English requests, validated prompts, saved edits, approval state and normal
exports are independent. No crop/retranscription, text-to-time alignment or extra
translation call is added here. Speaker evidence lives in a separate speaker_runs
SQLite table. Background completion cannot overwrite concurrent main text edits.
Role assignments have a run ID/version guard; stale writes fail rather than
silently replacing another assignment. At most one Doctor and one Patient may be
assigned; multiple Other speakers are allowed.

The backend verifies audio integrity, saves raw evidence before interval validation,
rejects non-finite/invalid bounds (0.25s end tolerance for rounding; no clipping),
and flags possible overlap while keeping the original intervals. It uses the
existing single background worker. Restart marks unfinished speaker attempts
failed without submitting a new request. Deletion blocks while a speaker request
is queued/running and purges its evidence on confirmed recording deletion.
No new authentication or deployment claims are made for this local prototype.

API: `POST /api/jobs/{id}/diarize` with `{"retry":false}`; GET
`/api/jobs/{id}/diarization`; PUT `/api/jobs/{id}/diarization/roles` with
`{"run_id":"returned UUID","base_version":1,"roles":{"A":"doctor","B":"patient"}}`.
Use actual returned speaker IDs/version, not these examples. Retry=true only
restarts a failed attempt; successful runs are not automatically replaced.

## Validation and remaining work

104 selected backend checks passed (87 prior checks, 13 new experimental-service
checks and 4 existing diarization-helper checks). New coverage verifies independent
approved text/history/export preservation; one request for duplicate clicks;
edits/approval during a blocked speaker call; active-delete protection; deletion
cleanup; invalid segment rejection; raw evidence preservation; explicit retry;
changed/missing audio; quota/timeout isolation; restart without another request;
and versioned/manual-role validation. Eight frontend static-render checks and the
TypeScript/Vite build passed. These use synthetic/mock-provider responses.

Live sample performance, browser interval playback/role controls and evaluator
acceptance remain for the live walkthrough. No accuracy claim follows from the
automated results. The previous browser tool had no available browser.

The user mentioned Nuance as an alternative to investigate; it is not integrated
or evaluated here. Other local diarization options remain in
[the local test plan](local-speaker-diarization-test-plan.md). A future known-doctor
reference test could use the API's optional 2–10s speaker sample; that is not
implemented, and identifying a known doctor does not establish all other roles.
