# Clinical extraction backend (milestones 3–4)

## 17 November: omitted missing-field flags

Saved v3 runs for recordings11 and12 returned HTTP200 but failed with
`missing_detail_flags`. Medication fields such as dose, route or duration were
already null, but the model omitted their exact names from `missing_details`.
This is mechanical response inconsistency, not evidence that the API request
failed. The older evidence-location fixes addressed different failures.

Current version: `clinical-extraction-v4-derived-missing-details`. After strict
schema and evidence validation, the backend adds any absent medication null-field
flags (name/dose/unit/route/frequency/duration) and measurement unit flags. It
never supplies a missing value, changes evidence, infers a clinical fact or
approves the draft. Existing model clarification flags are retained. Raw provider
responses remain unchanged; new runs record additions in `derived_missing_details`
as group/item index/field names. Reviewer saves retain strict validation.

The prompt also clarifies exact flag names, changing the request fingerprint.
Restart the backend, reload the selected approved transcript and use **Generate
clinical draft** for the new configuration. Existing successful/failed runs and
review history remain available. A fresh generation is still an explicit paid
text-only request; it does not retranscribe/retranslate the audio. The patch
does not automatically rerun or rewrite old failed runs.

### Offline inspection on either laptop

From the repository root, using that laptop's latest code:

```powershell
.\backend\.venv\Scripts\python.exe backend/audit_clinical_runs.py
```

This command reads local `data/main_app/jobs.sqlite3` in read-only mode and
replays saved responses through the current parser. It reads no API key and
makes no network request. `--db` can identify a non-default local database.
`--output-dir` can select a local output folder. The default output is under
`outputs/clinical-validation-audit/<timestamp>/`, containing diagnostics.json
and REPORT.md. Diagnostics include run IDs/statuses/failure codes, parser version,
derived flag locations and response hashes, without consultation text.

On this laptop, both17November failed v3 responses now validate in offline replay;
the three retained successful v3 responses still validate. Older v1/v2 evidence
failures can remain invalid. Replay only establishes mechanical validation of
these responses, not semantic accuracy, clinical approval or live API reliability.
The partner's failures are not diagnosed until her saved runs are inspected.
No batch recording upload is needed to inspect an already saved response.

## Follow-up source-ID correction

The live v2 retest still failed. It cited lines 101–104 in a 97-line transcript
and paraphrased one evidence quotation. v3 uses `clinical-extraction-v3-source-lines`.
Its strict response schema allows only the nonblank line IDs present in that
request. Wire evidence is now `{"source_line": N}`. The backend copies the
selected original line and assigns Unicode offsets directly. Multiple source
lines can support one fact through multiple evidence entries. It preserves
source text and retains legacy parsing for saved v1/v2 responses.

The original source snapshot remains authoritative. Source selection and factual
interpretation still require human review. A valid line reference alone cannot
establish clinical correctness. The next live generation must be explicitly
started after restarting the backend. Existing UI configuration detection exposes
Generate clinical draft for the updated request format without a frontend change.

## 11 November evidence-location correction

The doctor's live recording returned HTTP 200 but failed local evidence validation.
Read-only inspection found quotations joining source newlines with spaces and
short answers occurring more than once. Repeated retries reproduced the failure.

New requests use `clinical-extraction-v2-line-evidence`. The source is encoded as
numbered original lines and wire evidence includes `source_line_start` and
`source_line_end`. Local validation finds the quotation within that range. It can
restore whitespace differences to the exact original substring, preserving the
canonical stored quote and Unicode offsets. Word, number, case and punctuation
changes still fail. Missing or repeated matches within the chosen range fail.
Legacy quote-only responses remain supported when their location is unambiguous.

This changes the request configuration. After restarting the backend, use
**Generate clinical draft** for the current approved transcript. The old failed
run belongs to the previous request configuration, so its targeted retry is
inapplicable. Existing run history is retained. The updated configuration needs
one explicit live generation to evaluate its performance on the affected recording.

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
