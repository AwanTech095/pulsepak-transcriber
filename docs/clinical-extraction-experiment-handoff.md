# Clinical extraction: partner collection workflow

The three required artifacts in the supplied requirements image are available
directly on the Clinical draft page. Codex, database inspection and developer
tools are not required on the partner's laptop.

## Collect one experiment

1. Open a recording in Reviews. Listen/read and correct its English transcript
   as needed, then save and approve the exact saved transcript revision.
2. Open Clinical draft and explicitly generate the draft from that approved input.
   Generation uses the configured API; downloading existing results is free of
   new model requests.
3. Select **Download experiment files**. Extract that ZIP into the recording's
   experiment folder. This is the preferred single download for collection.
4. Use **Download initial JSON** if only the initial draft JSON is needed. This
   always exports saved clinical revision1, including when a later edited revision
   is on screen. It never substitutes unsaved edits or an edited revision.
5. Compare the initial generated facts against the exact approved_english.txt in
   that ZIP. Write expected facts independently from the approved input, then
   record matched, missed and incorrect/unsupported facts under a documented
   matching rule. Do not construct the reference fact list from model output alone.

## Files in the ZIP

| File | Meaning |
|---|---|
| approved_english.txt | Exact English input saved in this extraction run's approved snapshot; no added header or reformatted text |
| raw_extraction.json | Initial validated clinical draft, saved revision1, before clinical review edits |
| extraction_meta.json | Input revision/approval/hash, job/run IDs, actual saved model and prompt/version, request configuration, saved timing/token usage, derived flags, failures and retry links |
| raw_provider_response.json | Saved model API response, distinct from the backend-validated clinical draft; retained if a response was received |
| README.txt | File definitions and failure/interpretation notes |

Metadata uses the saved run's actual configuration, not the currently installed
prompt. Historical v3 and current v4 runs stay distinguishable. Request_seconds
includes network/provider handling; elapsed_seconds uses the saved worker-run
boundary. Unrecorded durations/tokens remain null rather than inferred.
Attempt history includes this recording's identical approved transcript revision
and content hash, across request-configuration changes. Other revisions are
excluded. A retry is identified by its actual retry_of link.

If extraction failed, the ZIP is still downloadable with approved input,
metadata/failure evidence, and any saved provider response. It omits
raw_extraction.json because no validated initial draft exists. Record the failure
and retries rather than treating it as a successful empty extraction. The initial
JSON download is unavailable until a validated initial draft exists.

Exports remain available for historical runs after transcript edits, using that
run's old approved input and an input_is_current=false marker. They do not change
transcripts, clinical revisions, approval or failed-run statuses.

## Combined English comparison file

The local collection supplied with this task is
`todo/clinical_extraction_evaluation/ALL_ENGLISH_TRANSLATIONS.txt`, plus13
individual recording/part files and translation_index.json. It uses the preserved
exports associated with the selected WER results; the index records source and
hash/version/status. Many supplied exports were DRAFT, so this combined file is
for reading/comparison/preparation, not proof of approved extraction input. Use
the per-run ZIP's approved_english.txt as the authoritative evaluation input.

Recordings3 and8 share a reference scenario with different voices. Keep both as
related recording variants if voice robustness is relevant; do not count them as
two independent clinical scenarios. For a time-limited unique-scenario evaluation,
preselect one and document that choice. Recording5 parts1/2 are related parts of
one consultation; retain that grouping. Do not silently join parts while claiming
their separate-run extraction results came from the combined input.

The combined translations and outputs contain consultation text and stay ignored
by Git. Share the comparison file with the project partner through the agreed
private channel. Do not expect a git pull to download private local evidence.

## Manual expected-fact checklist

Use these columns in the team's chosen worksheet; no facts are prefilled or
certified by the export:

| clip | fact_id | category | fact | value | unit | assertion | notes |
|---|---|---|---|---|---|---|---|
| recording identifier | unique fact identifier | clinical group | one independently checked fact | literal value | stated unit or unspecified | present/denied/uncertain/not_applicable | clarification or matching note |

Keep negation, uncertainty, missing medication details and value-to-fact
association explicit. Evidence offsets/quotes prove text location, not correct
clinical interpretation. Evaluation measures extraction from reviewed English,
not fully automatic audio-to-record clinical accuracy.

## Run the updated local app

Restart the backend after code changes. Refresh a running Vite development page;
restart/rebuild the frontend if serving a built preview.

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

These exports need no additional Python dependencies. Use the partner's own
existing backend/.env; no key is included in any download.
