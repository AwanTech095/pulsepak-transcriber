# PulsePak Transcriber - development and report handoff

Prepared: 7 November 2026
Target: report and stable prototype ready for 11 November; 12 November is contingency only if permitted by the actual deadline.

## 1. Instructions for the development assistant

This is a portable handoff to the separate DEVELOPMENT repository. Inspect the actual code, applicable AGENTS.md, current README and latest dated implementation notes before editing. Do not assume that every documented feature has passed browser acceptance.

Start with a short status table: implemented and verified / implemented but acceptance pending / missing / blocked. Then complete the assigned track. Preserve unrelated local changes and the accepted recording, transcription, translation, revision, approval and export behavior. Do not rebuild working modules from scratch.

Older notes contain superseded Gemini, Whisper/Qwen and diarization decisions. Resolve the current state using actual code and recent dated evidence. Keep credentials on the backend and out of source control, logs, screenshots and report evidence.

This submission demonstrates the transcriber plus completed bounded extensions. It does not claim completion of the full PulsePak platform.

## 2. Team responsibilities

| Owner | Track | Required output |
| --- | --- | --- |
| Rabbi | A: offline capability and final integration | Reliable web capture/upload queue, browser acceptance and merged stable build |
| Clinical extraction partner | B: clinical extraction and draft review | Evidence-backed structured draft from an approved transcript revision, with editable/versioned review |
| Diarization partner | C: separate speaker detection | Bounded investigation/improvements, manual roles and honest accuracy limitations |
| All three | D: evaluation and report evidence | Reference recordings/text, executed cases, screenshots, raw outputs and measured results |

Agree branches, shared-file ownership and contracts before parallel development. Each partner returns implementation AND evidence. No partner should independently replace shared application/store/API files.

Priority: preserve baseline -> finish offline acceptance -> complete bounded extraction -> investigate independent diarization -> merge, evaluate and document. Do not make reliable diarization a dependency of extraction.

## 3. Baseline to inspect and preserve

The supplied documentation describes:

- React/TypeScript frontend, Python/FastAPI backend, local single-user operation.
- SQLite application state and local audio files.
- Microphone start, pause, resume, stop and preview; existing-recording upload.
- Original-language transcription using gpt-4o-transcribe.
- Separate English translation using gpt-4.1-mini.
- Original/English text review alongside audio playback.
- Versioned corrections and approval of an exact saved transcript revision.
- TXT and formatted HTML export of saved transcript revisions.
- Local persistence, confirmed deletion and failure/restart handling.
- IndexedDB offline upload queue and shell caching, requiring browser verification.
- Separate experimental gpt-4o-transcribe-diarize processing, speaker text/time intervals, interval playback and manual Doctor/Patient/Other/Unassigned assignment.

Historical logs report 104 selected backend checks and eight frontend render checks after separate speaker detection was restored. Rerun the actual suite; these are not fresh results. Mocked-provider tests establish application behavior, not linguistic quality.

Locate existing code rather than assume names are unchanged: frontend/, backend/main_app/, backend/tests/, backend/main_app/diarization.py, backend/main_app/runtime.py and docs/experimental-diarization.md.

Preserve accepted provider prompts/configuration and raw outputs unless an intentional change is necessary. Document any such change and rerun affected evaluation.

## 4. Shared integration contract

These describe required meanings. Adapt to existing identifiers/endpoints; do not create duplicate APIs merely to match this document.

- [ ] Recording/upload identity remains stable across retries; verify audio integrity using the existing contract.
- [ ] Jobs distinguish pending, processing, success and failure without false completion.
- [ ] Agree whether original and English text share one saved revision or have separate linked versions.
- [ ] Extraction identifies the exact saved approved input revision(s), never unsaved editor text.
- [ ] Clinical drafts have their own saved versions and separate approval metadata.
- [ ] Input edits make dependent drafts stale while preserving historical versions/approvals.
- [ ] Speaker runs/results/roles never overwrite preferred transcripts, clinical drafts or approvals.
- [ ] Agree queue acknowledgement, duplicate-upload, conflict and deletion/tombstone semantics.
- [ ] Agree shared frontend/API/store ownership and database migration approach.
- [ ] Share fixture drafts early so extraction frontend work can proceed independently.

## 5. Track A - offline capability

### Goal

Finish and verify the WEB transcriber's ability to preserve completed recordings without connectivity and upload them safely later. Inspect the existing queue/caching implementation first; complete gaps rather than build a second queue.

This is NOT the future Android offline implementation. Transcription, translation, extraction and speaker detection still require backend/provider connectivity.

### Implementation checklist

- [ ] Document supported browsers, local/secure-origin assumptions and production build used for testing.
- [ ] Verify a previously loaded app can reopen offline if that capability is claimed; first-time uncached offline loading need not be supported.
- [ ] Verify record, pause, resume, stop and preview while disconnected where the browser/platform permits.
- [ ] Durably save completed audio and metadata in IndexedDB before showing that it is saved.
- [ ] Preserve completed pending recordings after refresh and browser close/reopen.
- [ ] Show clear saved-on-device, pending, uploading, received, processing and failed states using the existing state model.
- [ ] Reuse the same upload identity for retry, reconnect and duplicate clicks.
- [ ] Confirm backend receipt before marking upload successful or removing the pending local copy under the agreed policy.
- [ ] Preserve audio after upload/network/server failures; expose explicit retry and useful errors.
- [ ] Recover from a connection lost during upload without duplicate accepted recordings/jobs.
- [ ] Distinguish same-identity/same-audio retry from same-identity/different-audio conflict; never overwrite accepted audio silently.
- [ ] Respect confirmed deletion/tombstones so a stale queue cannot resurrect deleted recordings.
- [ ] Handle storage failure/full storage, microphone refusal and invalid/oversized input visibly.
- [ ] Do not cache secrets or unrestricted sensitive API responses; do not add offline patient-record access this week.
- [ ] Preserve online transcript review, exact-version approval, export and deletion.

Do not claim an ACTIVE recording survives browser closure unless actually implemented and tested. Persistence of completed drafts is a narrower capability. Browser storage is not unlimited or guaranteed permanent.

### Required real-browser cases

1. Previously loaded application reopened offline.
2. Offline recording completed, page refreshed and queued audio replayed.
3. Completed pending draft preserved after browser close/reopen.
4. Reconnection uploads once and reconciles queue state.
5. Interrupted upload retries without data loss or duplicate jobs.
6. Repeated retry/reconnect actions preserve one logical recording.
7. Backend/provider failure produces an honest pending/failed state.
8. Stale queued data does not silently undo confirmed deletion.
9. Microphone/storage errors do not produce false saved/success states.

Capture actual results, screenshots, environment and limitations. A failed online request followed by manual upload is not proof of a completed offline queue.

## 6. Track B - clinical extraction and draft review

### Goal

Approved transcript -> structured draft -> schema/evidence checks -> human correction -> saved clinical draft revision -> separate approval.

Keep this inside the existing React/FastAPI application and persistence approach. Do not require a patient registry, HAPI, PostgreSQL or Android.

Choose and document one bounded input route: approved original text OR approved English translation. If English is used, label evidence as translation evidence and display the approved original alongside it. Do not invent source-language sentence alignment.

### Minimum draft information

- Symptoms/history explicitly mentioned.
- Explicit measurements and associated values/units.
- Explicit medicines and available dose/frequency/duration/route.
- Explicit instructions and follow-up.
- Present, denied or uncertain assertion where applicable.
- Supporting quote from the selected approved input.
- Missing details left null or flagged for clarification.
- Recording/job identity, exact input revision(s) and extraction configuration.

Include a diagnosis only if explicitly stated by the clinician. Do not infer diagnoses, recommend treatment or invent missing doses/instructions.

### Implementation checklist

- [ ] Define one small validated JSON/Pydantic schema and fixtures before integration.
- [ ] Require an approved saved input revision; reject unsaved/unapproved input.
- [ ] Reuse existing backend provider/job infrastructure where practical; document the extraction configuration.
- [ ] Validate output structure and exact supporting quotes; flag unsupported items instead of hiding failures.
- [ ] Preserve raw extraction separately from reviewer edits and retain useful failure evidence.
- [ ] Provide a simple review section with grouped editable fields and visible evidence.
- [ ] Save clinical draft versions locally with separate exact-version approval.
- [ ] Mark old-input drafts stale after transcript/translation edits, including edits while extraction is running.
- [ ] Ensure re-extraction/new draft edits do not inherit current approval.
- [ ] Preserve older drafts/approvals as history rather than deleting audit evidence.
- [ ] Handle invalid JSON, provider failure and stale input without corrupting accepted transcripts or exports.
- [ ] Optional only after core completion: saved-draft JSON export; do not redesign existing transcript exports.

A literal quote match establishes grounding in the chosen text, not clinical correctness. This module creates a LOCAL CLINICAL DRAFT, not a published FHIR/longitudinal patient record.

### Required tests

1. Unapproved/unsaved input cannot start extraction.
2. "No fever" remains denied.
3. Missing medication dose remains missing/flagged.
4. Unsupported facts or absent evidence are flagged/rejected under the documented policy.
5. An input edit during processing cannot make an old-input draft current.
6. Draft edits/re-extraction do not inherit approval.
7. Saved drafts and history survive restart.
8. Preferred transcripts, existing approvals and transcript exports remain intact.

Definition of done: schema/fixture checks pass; at least two role-play recordings complete the integrated browser workflow; raw output, versions and test evidence are preserved. A standalone JSON mockup is not an integrated module.

## 7. Track C - separate diarization investigation

### Goal

Reproduce and, where feasible, improve speaker detection without changing preferred original/English transcripts. The latest documentation restored a separate experimental panel on 22 October; older withdrawal notes are historical.

- [ ] Reproduce the baseline on an agreed small set of fictional two-speaker recordings.
- [ ] Preserve raw baseline output before changing behavior.
- [ ] Record missed turns, merged speakers, short-turn failures, overlap and boundary problems.
- [ ] Choose one bounded improvement and compare on the same recordings; avoid a new model stack without a runnable path.
- [ ] Keep speaker output, rough speaker transcript and role mappings separate from preferred text and approvals.
- [ ] Preserve manual Doctor/Patient/Other/Unassigned assignment; speaker labels are not automatic clinical roles.
- [ ] Validate time bounds and show uncertainty/overlap honestly.
- [ ] Check interval playback against original audio; do not claim verified preferred-text timestamps.
- [ ] Isolate failures, retries, duplicate requests and restarts from the main workflow.
- [ ] Preserve explicit-run behavior; do not initiate additional paid processing automatically during merge/restart.
- [ ] Verify speaker processing/role edits leave preferred text, revisions and exports unchanged.
- [ ] Check cleanup of speaker evidence during confirmed deletion.
- [ ] Retain the stable implementation if the candidate is worse; document the result and limitations.

Speaker/segment counts alone are not diarization accuracy. Report DER only if human reference timelines and a defined scoring protocol exist. Otherwise provide clearly labeled exploratory turn/boundary analysis; do not invent DER. Distinguish development examples from independent evaluation clips.

Deliverable: baseline versus candidate outputs/configuration, tests, browser evidence, decision and unresolved limitations. Perfect diarization is not a submission gate; a well-supported negative result is useful.

## 8. Shared evaluation - start alongside coding

- [ ] Record separate development clips for configuration changes.
- [ ] Aim initially for 12 evaluation clips of about 45-90 seconds: four Urdu-dominant, four Pakistani Punjabi-dominant and four mixed-language including English terms. Report actual counts, not targets as facts.
- [ ] Use fictional scenarios and obtain speaker permission for recording/provider processing.
- [ ] Prepare references by listening to ACTUAL audio; a planned script is not automatically the correct reference.
- [ ] Cross-check important names, numbers and negations; have a second member review a stated subset.
- [ ] Prepare reference facts from what was actually spoken for translation/extraction scoring.
- [ ] Freeze spelling/script/number normalization and equivalent-fact matching rules before final scoring; retain raw and normalized text.
- [ ] Freeze model/prompt/configuration after development clips, not repeated tuning on final evaluation outputs.
- [ ] Preserve raw automatic output separately from human corrections.
- [ ] Record audio duration, processing time definitions, configuration, failures, attempts and environment.
- [ ] Save reproducible scoring scripts, manifest, references, raw results and result tables.

| Area | Report evidence |
| --- | --- |
| Transcription | Per-clip and pooled WER, important-term/number errors and negation preservation |
| Translation | Correctly preserved reference facts, omissions and distortions |
| Runtime/reliability | Audio duration, processing time, failures/retries and environment |
| Extraction if complete | Fact precision/recall/F1 under a defined matching policy, assertion errors and evidence matching |
| Diarization | Appropriate reference-scored metrics if feasible; otherwise bounded qualitative error analysis |
| Offline | Executed browser cases, persistence and duplicate/data-loss outcomes |

Compute pooled WER from pooled error/reference-word counts and state the aggregation. Explain mixed-script effects. WER is not the main translation metric or a clinical-safety score. Quote matching does not prove clinical truth. Include failed cases in sample accounting.

A small role-play dataset supports preliminary findings, not real-clinic effectiveness. If no clinician reviews it, call it team reviewed. Historical song tests are exploratory stress tests, not consultation benchmarks. Add an alternate-model comparison only if it is already runnable on the same frozen data without delaying required evidence.

## 9. Merge and regression checklist

- [ ] Agree a common base revision and contracts before separate implementation.
- [ ] Each partner supplies focused changes, tests, schema/configuration notes and evidence; exclude secrets and private audio from Git.
- [ ] Review database changes together; back up local data and test on a disposable copy, not by wiping existing recordings.
- [ ] Resolve shared-file conflicts deliberately rather than selecting entire competing versions.
- [ ] Verify the baseline/offline work, then integrate extraction and independent speaker changes with their safeguards.
- [ ] Run the actual merged automated suite and frontend build.
- [ ] Run online capture/review/approval/export, offline/reconnect, extraction if included and speaker processing without preferred-text changes.
- [ ] Verify restart persistence and confirmed deletion with disposable data.
- [ ] Respect the existing single-backend ownership lock; do not delete locks or run competing processes on the same store.
- [ ] Record final commit/build and freeze evaluation settings.
- [ ] Repeat affected checks after material fixes; do not attach an unrelated pre-merge log as final evidence.

Keep unfinished work on its branch rather than break the submission build.

## 10. Evidence every partner must return

Use one agreed directory in the DEVELOPMENT repository, for example docs/report-evidence/.

- [ ] Module purpose, implemented behavior, procedures, design decisions and actual limitations.
- [ ] Changed files, dependencies, configuration names without secret values and migration notes.
- [ ] Exact branch/commit/build, test date and environment.
- [ ] Current automated test logs with mocked/live-provider distinction.
- [ ] Manual cases: ID, objective, module/version, preconditions, steps, expected result, actual result, tester/date and outcome.
- [ ] Actual application screenshots and sanitized representative outputs.
- [ ] Passed, failed, blocked and not-executed cases distinguished honestly.
- [ ] Requirement coverage marked implemented/partial/future/not evaluated; no broad requirement claimed from one overlapping feature.
- [ ] Dataset/configuration manifest, references, raw outputs, scoring script and result tables where applicable.
- [ ] Brief report handoff stating exactly which claims are supported.

Useful screenshots: offline pending and reconciled upload; original/English review; saved revision/approval; selected-revision export; draft with evidence and missing/denied facts; stale draft after input edit; speaker panel/manual roles; useful failure state.

Do not substitute proposed GUI designs for implementation screenshots or historical counts for current test results. No credentials or real patient identifiers in evidence.

## 11. Mapping work to report chapters

### Chapter 7 - Implementation and Test Cases

Describe actual stack/scope, capture/offline queue, processing jobs/providers, original/English review, versioning/approval, export/lifecycle, separate speaker feature and completed extraction. Explain procedures, not pasted programming code. Include real screenshots, executed cases, current test metrics and limitations. Keep manual and automated counts separate.

State local single-user operation and unimplemented full-platform features accurately. A successful web queue does not complete the proposed Android offline use case.

### Chapter 8 - User Manual

Inclusion is pending the actual portal requirement. Preserve workflow notes/screenshots for a concise prototype manual if required. Do not let this uncertainty delay evidence collection.

### Chapter 9 - Experimental Results and Discussion

Return dataset/annotation details, configuration, metrics, measured results, error examples and limitations. Separate scored experiments from exploratory observations. Do not invent accuracy, clinical validation, service capacity or time savings.

### Chapter 10 - Conclusion and FYP-II Plan

Return achieved/partial/future objective status, findings, limitations and subsequent work packages with dependencies, owners and target dates.

### Earlier chapter updates for the REPORT chat

- Current OpenAI prototype baseline versus historical alternatives/experiments.
- Implemented SQLite/local files versus proposed PostgreSQL/HAPI.
- Web offline queue versus proposed Android offline functionality.
- Transcript approval versus clinical draft approval versus FHIR publication.
- Separate experimental diarization with unresolved accuracy limitations.
- Updated prototype summaries, technology-status tables, executive summary and Chapter 1 roadmap.
- Preserve one Android app with two role views and the proposed native-services deployment direction.

The development chat returns evidence/suggested wording. The report chat integrates it into the existing LaTeX structure while preserving formatting. Do not claim the report itself has been updated from an unrelated development folder.

## 12. Deadline gates

| Date | Gate |
| --- | --- |
| 7 November | Inspect repo, agree contracts/ownership, baseline checks, start recordings and parallel bounded work |
| Evening 8 November | Offline demonstrable; extraction meets done criteria or excluded from submission build; speaker investigation has a decision/evidence |
| 9 November | Feature freeze, stable merge, final tests/experiments, screenshots and logs |
| 10 November | Reproduce results and complete evidence handoff; report assembly and consistency updates |
| 11 November | Final report/build checks and submission target |
| 12 November | Contingency only if confirmed deadline permits |

If time slips, protect stable transcriber functionality, offline evidence and report quality. Bound diarization work rather than chase perfect accuracy. Incomplete extraction is in progress/future work, not an implemented module.

## 13. Deferred beyond this submission pass

Patient identity/registration/encounters; FHIR mapping and HAPI publication with retry reconciliation; PostgreSQL migration; Keycloak/multi-user access; one Android app with patient/health-worker views; reminders and questionnaires; follow-up; descriptive analytics; live contextual prompts; fine-tuning; GPU service deployment; production hosting/hardening.

These remain full-project objectives. Do not describe this prototype as clinic-ready, clinically validated, real-time, fully offline, automatically role-aware or a completed patient-record platform.

## 14. Starter message for Rabbi's development chat

Read this handoff and applicable repository instructions. I own Track A offline capability and final integration; my partners own Track B extraction and Track C diarization separately. Inspect the current implementation before editing. Preserve accepted transcription/translation behavior, saved revisions, approvals and exports. Complete and verify offline recording persistence, stable-identity queued upload, reconnect/retry and honest status in a real browser. Coordinate shared contracts/files, retain report evidence and prepare to merge the partners' stable work. Follow the dated gates, keep full-platform modules out of this pass and distinguish tested facts from assumptions.
