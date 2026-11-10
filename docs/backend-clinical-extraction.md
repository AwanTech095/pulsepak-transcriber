# Clinical extraction backend (milestones 3–4)

User reviewed the standalone output and reported it looks good. This step connects
the same extractor to the current saved/approved transcript and persists an initial
clinical draft. Editable saved clinical revisions, separate approval and frontend
integration are now implemented; see [clinical review walkthrough](clinical-review-ui.md).
This is a local draft, not a FHIR
publication or a clinically validated record. No new transcription/translation or
speaker requests are needed to extract from an existing approved transcript.

## Storage and behavior

The default SQLite file is **`data/main_app/jobs.sqlite3` from the repo root**.
The earlier discussion's `backend/data/...` path was inaccurate. Custom data_dir
changes the directory. The existing jobs/revision tables are preserved.

- `clinical_extraction_runs`: one append-only run identity per attempt, containing
  exact approved source+English snapshots, revision/approval context, request and
  prompt hashes, model configuration, raw response when received, token usage,
  status/failure information and a targeted retry relationship. Run status/raw
  evidence update during processing; previous run rows are never overwritten.
- `clinical_draft_revisions`: immutable validated initial revision 1 per successful
  run, using the agreed ClinicalDraft schema and backend-owned provenance. Raw
  provider output is retained separately. Reviewer edits append new revisions;
  the generated revision 1 and previous revisions remain unchanged.
- `clinical_reviews`: current clinical revision, optimistic review version and
  exact-version approval metadata, independent of transcript approval.
- `clinical_review_events`: generation, saves, approvals and approval invalidation
  history. Existing initial drafts are lazily imported once without approval.

Tables/index are created transactionally and idempotently on app construction.
Generation uses the existing single worker pool and persistent backend key.
No successful draft inherits transcript approval. The canonical ClinicalDraft
envelope always identifies a draft artifact; separate returned review metadata
records whether the current saved clinical version has local approval.

## API contract

| Method and path under `/api/jobs/{job_id}` | Behavior |
| --- | --- |
| POST `/clinical-extraction` | Queue/reuse extraction for exact approved input |
| GET `/clinical-extraction` | Latest run and initial draft, or status=not_started |
| GET `/clinical-extraction/runs` | Ordered run summaries without source/raw payloads |
| GET `/clinical-extraction/runs/{run_id}` | That recording's selected historical run and draft |
| GET `/clinical-extraction/runs/{run_id}/revisions` | Immutable clinical versions and approval events |
| PUT `/clinical-extraction/runs/{run_id}/review` | Save corrected content as a new clinical revision |
| POST `/clinical-extraction/runs/{run_id}/approve` | Approve the exact current saved clinical revision |

POST body:

```json
{"base_version": 3, "revision": 2}
```

Use actual review_version/current_revision from the saved approved job; the numbers
above only illustrate the format. No client-supplied transcript/content is accepted.
Checks and reservation occur in one SQLite write transaction. The stored revision
must match current text and its snapshot hash. Unapproved or stale versions return
409; unsupported/empty/over-limit input returns 422. Initial generation has a
30,000-character English input limit. Missing prompt returns 503 without billing.

Runs progress queued -> processing -> completed or failed. The successful result
contains draft_revision=1, draft, input_snapshot and raw evidence; a failed run
never publishes a validated draft. Full outbound request is retained in SQLite but
omitted from API responses. API raw evidence is diagnostic, not accepted facts.

Repeated starts for the same latest revision/request configuration reuse its active
or completed run. This milestone does not force regeneration of successful output.
Retrying a failed run requires its exact run ID:

```json
{"base_version": 3, "revision": 2, "retry_run_id": "<actual-failed-run-UUID>"}
```

A delayed duplicate retry reuses the retry attempt, even if that attempt also
failed; another charge requires explicitly targeting the newer failed run ID.
Changed revision/configuration requires a fresh start rather than a stale retry
target. New approved revisions create new runs while retaining previous history.
At most one active extraction per recording is allowed.

## Changes, restart and deletion

- GET calculates stale from the current approved joint revision and exact saved
  source/English text, even if only source-language text changed. History remains.
- If input changed while queued, the worker cancels before sending a request.
- If input changes during an in-flight request, its result may complete and be
  stored against the old snapshot, but it is marked stale. No new request starts
  automatically and no old draft becomes current for the new transcript.
- Restart marks queued/processing runs failed/interrupted and retains captured
  evidence. It never resubmits a possibly billed request automatically.
- Active extraction blocks recording deletion. A completed/failed/cancelled run
  and its drafts, clinical review state/events and raw evidence are purged by existing confirmed recording deletion.
  The existing tombstone still blocks stale offline reuploads.

Preferred transcripts, joint approvals, history, exports and the independent
speaker component remain separate. Clinical draft approval is now a separate local
review action; it is not authenticated clinical sign-off or FHIR publication.

## Test through your running backend

1. Restart the backend to load these routes. Keep its existing backend/.env key:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

2. In the app, select a completed recording, review/save both transcripts and click
   the existing transcript approval action. Do not approve blindly for this test.
3. In another terminal, list recording IDs (read-only, no API billing):

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_clinical_extraction.py --list
```

4. Copy an approved recording's UUID and run:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_clinical_extraction.py --job-id "<recording-UUID>"
```

This starts only extraction. Outputs under ignored
`outputs/backend-clinical-extraction/<time>-<id>/` include run.json, the successful
clinical-draft.json and read-only review.html. Approval/input provenance comes from
the backend. Open the page to inspect results, or use the dedicated Clinical draft page
to edit/save/approve directly.
The helper never reads an API key, edits transcripts or auto-approves anything.

If the wait times out or a start's delivery is uncertain, inspect the folder and
poll without another POST:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_clinical_extraction.py --resume "<printed-test-folder>"
```

Explicit retry, only after inspecting a failed run:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_main_clinical_extraction.py --job-id "<recording-UUID>" --retry-run-id "<failed-run-UUID>"
```

## Verification

Mocked backend tests cover approved input, unsaved/stale/unapproved rejection,
snapshot integrity, strict validation, no repeat charge on duplicate starts/retries,
exact source evidence, persistence/restart, historical runs, edits in flight,
cancellation before requests, missing key, failures, helper start/resume and
confirmed deletion cleanup. No real consultation/key or paid request is used by
these tests. Existing transcription/review/export/speaker/lifecycle tests are run
alongside them. User still needs an integrated live backend extraction test.

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_clinical_backend.py backend/tests/test_clinical_schema.py backend/tests/test_clinical_extraction.py -q
```

The user has verified the backend extraction on their recording. Clinical
review/version approval and UI integration are implemented next; integrated browser
acceptance is still pending. See the clinical review walkthrough for test cases.
