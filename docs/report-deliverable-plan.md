# Report-first handoff: current prototype and evidence plan

**User correction, 7 November:** development must precede report finalization.
Target includes offline, separate diarization and clinical extraction. The report-
first sequence below is historical planning, not the current work order. Offline
implementation/verification is active; see [offline capability](offline-capability.md).
The recorded baseline tests here predate those changes; final merged evidence must
be regenerated after the three modules are completed and accepted.

Reviewed 7 November 2026 against PulsePak_Development_TODO.md, current source,
recent discussion notes and saved experiment evidence. This is a development-side
report handoff, not an edit to the LaTeX report. No new application module is
implemented by this audit. The user's latest direction is to prioritize report
work; the TODO's development tracks remain separate pending work.

## 1. Status of this checkout

| Status | Area | Defensible report statement |
| --- | --- | --- |
| Implemented; freshly automated-verified | Upload validation, duplicate-safe jobs, source/English stages and failure/retry behavior | Local API-backed completed-recording workflow with mocked-provider regression coverage; historical live source/English examples exist |
| Implemented; freshly automated-verified | Joint source/English revisions, stale-write rejection, exact-version approval and saved-revision TXT/HTML | Both text fields share one saved revision/approval; edits invalidate current approval; this is local review, not authenticated clinician sign-off |
| Implemented; freshly automated-verified | SQLite persistence, local audio, integrity checks, restart recovery, single-store ownership and deletion | One local backend/worker, manual retention/deletion and deletion replay protection; no production or facility-load claim |
| Implemented; browser acceptance pending | Microphone capture/pause/resume/preview and web offline drafts/queue/cache | MediaRecorder, IndexedDB and production service-worker code exists; browser close/reopen/reconnect/storage-error evidence is still needed |
| Implemented; service tests pass, quality unresolved | Independent speaker detection, interval playback and manual roles | Separate speaker model text/times do not overwrite preferred transcripts; clinical roles are user-assigned; no validated preferred-text timestamps |
| Missing from this checkout | Clinical extraction and versioned clinical draft review | Track B is planned, not an implemented result; partner work needs inspection/integration/evidence before inclusion |
| Missing as a formal evaluation package | Frozen independent speech dataset, references, scoring and final browser case log | Historical development examples support exploratory discussion, not a pooled accuracy claim |
| Deferred platform work | Identity/encounters, FHIR/HAPI, PostgreSQL, Keycloak, Android, reminders, analytics, live prompts, production hosting | Future work; existing local web features do not complete these report-wide obligations |

Nothing is blocked from drafting Chapters 7/10. Final Chapter 9 quantitative
claims await actual evaluation data; final inclusion of Chapter 8 awaits the
portal/template requirement. Missing evidence is not the same as missing code.

## 2. Fresh baseline evidence

Audit date: 7 November 2026. Selected suite, not all repository experiments:

| Automated group | Passed checks |
| --- | ---: |
| Independent diarization service | 13 |
| Backend reliability | 19 |
| Recording lifecycle | 12 |
| Saved-revision exports | 12 |
| Versioned review/approval | 13 |
| Main app behavior | 10 |
| OpenAI source/English integration | 16 |
| Backend check client | 2 |
| Prompted transcription helper | 3 |
| Diarization request helper | 4 |
| **Selected backend total** | **104** |
| **Frontend static-render checks** | **8** |

TypeScript/Vite production build also passed. Keep these three outcomes separate;
do not call this 112 browser tests or 104 speech-accuracy tests. No failed/skipped
cases in the selected runs. One existing Starlette/httpx deprecation warning.

Tests used synthetic audio, temporary stores and mocked inference. They establish
application safeguards, not WER, translation fidelity, diarization accuracy,
clinical safety, real API latency or production capacity.

The baseline is **main with uncommitted modifications**, not the code of HEAD
d9ddf6f alone. The audit records full source hashes and environment locally under
outputs/report-audit/20261107/. A sanitized portable evidence bundle is under
[report-evidence/2026-11-07](report-evidence/2026-11-07/summary.json).
Re-run affected checks and record a final frozen build after any partner merge.

## 3. Chapter 7: Implementation and Test Cases

Draft these sections now from actual code and evidence:

1. **Implemented scope and architecture:** React/TypeScript, FastAPI, SQLite,
   audio files outside SQL, one in-process background worker and local operation.
   Distinguish this implementation from proposed full-platform architecture.
2. **Capture/intake and web queue:** consent acknowledgement, recording controls,
   file/size/duration validation, stable recording UUID, completed-draft persistence,
   receipt acknowledgement and retry/conflict handling. Mark browser claims pending.
3. **Transcription/translation:** whole-recording gpt-4o-transcribe then
   gpt-4.1-mini English; backend-only credential loading; accepted prompt hashes;
   raw evidence separate from corrections; source checkpoint retained on failure.
4. **Review/approval:** one joint revision for source and English; audio playback,
   immutable snapshots/events, stale version checks, exact saved-version approval.
   Editing source does not automatically retranslate English.
5. **Export/lifecycle/reliability:** selected-revision exports, approved/draft/
   superseded labels, explicit deletion, tombstones, recovery and ownership lock.
6. **Separate diarization:** explicit request, independent speaker_runs storage,
   rough model text/intervals, manual role mapping, failure isolation and limitations.
   No preferred-text alignment is integrated.
7. **Testing method/results:** split backend automation, frontend static rendering,
   real-browser acceptance and linguistic evaluation. Describe procedures and
   outcomes rather than pasting code.

Only add an extraction implementation section after Track B meets its definition
of done. Otherwise describe its interface/design and mark it not implemented.

### Report test-case catalogue

These are reporting groups drawn from existing tests, not extra executed cases.
Use JUnit to identify individual automated parameters/counts. For every manual
case record ID, objective, build, preconditions, steps, expected result, actual
result, tester/date, outcome and screenshot/log. Blank actual results mean NOT RUN.

| ID | Case/objective | Expected result | Current evidence |
| --- | --- | --- | --- |
| TC-01 | Valid recording upload and processing | Persist audio/job; source and English become reviewable | Automated pass, mocked provider |
| TC-02 | Invalid/empty/unsupported/oversized input | Reject without accepted orphan or inference | Automated pass |
| TC-03 | Duplicate/concurrent submission | Same UUID/audio gives one logical job; differing bytes conflict | Automated pass |
| TC-04 | Timeout/partial translation/restart | Retain source/audio; explicit retry; no silent paid resubmission | Automated pass |
| TC-05 | Save changed/unchanged text | New joint revision only when changed; retain provider originals | Automated pass |
| TC-06 | Two-session stale save/approval | Reject stale token without losing the current saved revision | Automated pass |
| TC-07 | Approve then edit | Approval references saved revision; later edits require new approval | Automated pass |
| TC-08 | Current/older TXT and HTML exports | Exact saved text/status; safe HTML and Urdu/English handling | Automated pass; screenshot needed |
| TC-09 | Deletion, missing audio and stale queued ID | Confirm/purge safely; no resurrection; missing audio retains text | Automated pass; browser walkthrough needed |
| TC-10 | Speaker run during review/approval | Independent results; main edits/export unchanged | Automated pass; playback/role browser case needed |
| TC-11 | Speaker failure/retry/restart/role conflict | Visible isolated failure; explicit retry; stale role update rejected | Automated pass |
| TC-12 | Microphone start/pause/resume/stop/preview | Correct timing and playable completed audio | Controls have static checks; real-browser execution NOT RECORDED |
| TC-13 | Offline completed recording + refresh/reopen | Persist playable audio and metadata on device | Browser execution NOT RECORDED |
| TC-14 | Reconnect/interrupted upload/repeated retry | Receipt reconciles queue; no data loss or duplicate job | Backend idempotency pass; browser execution NOT RECORDED |
| TC-15 | Denied microphone/full or failed storage | Honest error; never show false saved/success | Browser execution NOT RECORDED |

Screenshots needed: actual consultation/recording state; source+English review;
saved approval; stale-review conflict; opened export; offline pending/reconciled;
speaker intervals/manual roles; a useful failure state. Existing report-figures
are extracted from the earlier PDF and must not substitute for current app captures.

## 4. Chapter 8: User Manual, if required

Use the same screenshot collection for a concise capture/upload -> review ->
save -> approve -> export walkthrough, with separate speaker controls. Confirm
whether the portal requires this chapter; do not guess its required format.

## 5. Chapter 9: Experimental Results and Discussion

Start with evaluation design and empty result-table structures. Populate numeric
results only after running/scoring the frozen dataset.

- **Dataset:** TODO target is 12 fictional 45-90s clips: four Urdu-dominant,
  four Punjabi-dominant and four mixed-language. This is a target, not an existing
  sample count. If fewer are completed, report the actual count and limitation.
- **Reference:** transcribe what was actually spoken, not merely the planned
  script. Record reviewer identity/role and a second-review subset. Preserve
  development versus independent evaluation separation.
- **ASR:** per-clip WER, pooled WER = pooled(S+D+I)/pooled(reference words),
  defined normalization and analysis of names/numbers/negation/medical terms.
  Punjabi/Urdu script and equivalent phrasing can affect token scores; retain
  raw text and predeclare normalization. Do not interpret WER as clinical safety.
- **English:** reference fact preservation, omissions, distortions and critical
  numbers/negations. Do not use ordinary source-language WER as translation quality.
- **Runtime:** record audio length, ASR/translation stages, queue/upload if measured,
  total time definition, failures/attempts and environment. Distinguish mocked-test
  runtime from real provider performance; a single run is not a capacity benchmark.
- **Diarization:** qualitative missed/merged turns and boundary examples unless
  human reference timelines and a scoring protocol support a metric. Do not invent
  DER or treat segment counts as accuracy. Separate manual correction from raw output.
- **Extraction:** only if integrated/evaluated: defined fact precision/recall/F1,
  denied/uncertain assertions, missing doses, evidence matching and stale-input cases.
- Include failed clips in accounting. Discuss small role-play data, team review,
  optional diarization, local-only deployment and absence of clinical validation.

### Existing historical material worth preserving

- Accepted backend source/English development run 20261018T134653Z-3bb0e339:
  saved audit reports 10.844s processing and matching prompt/output/database evidence.
  Use only as one historical development observation, not a new mean latency.
- Diarization run 20261018T153216Z-fce5dcd3: documented missed/shifted turns on
  56.68s audio, 29.295s request. Its interval comparisons are explicitly not DER.
- Alignment pilot 20261018T111913Z-eb3dedca: one 18-turn user-confirmed sample,
  using reviewed timing. Not integrated automatic alignment or general timing proof.

No evidence inspected establishes a completed 12-clip benchmark, a current formal
WER/translation-score table or independent clinical evaluation.

## 6. Chapter 10: Conclusion and FYP-II Plan

Summarize achieved, partial and future objectives with evidence references. Put
unfinished extraction/offline acceptance in in-progress/future categories according
to the submission freeze, not under completed features. Keep broader objectives:
patient/encounter identity -> access control -> approved-input extraction/clinical
review -> FHIR validation/publication -> Android role views/offline sync -> follow-up,
reminders and analytics. Track live prompts, speaker improvements, GPU service and
production hardening separately. Assign owners/dependencies/target milestones;
do not promise all full-platform work for this week's submission.

## 7. Next actions, report first

1. Confirm submission scope and chapter/template requirements. Default planning
   baseline is the current prototype; add partner extensions only with actual evidence.
2. Draft Chapter 7 from this baseline and preserve automated proof now. In parallel,
   collect current screenshots and execute the existing browser cases. No app redesign.
3. Freeze a small evaluation protocol/configuration; team prepares recordings,
   references and runs. Build Chapter 9 from measured outcomes, including failures.
4. Draft Chapter 10 and, if required, Chapter 8. Update earlier report technology/
   architecture/scope tables for consistency (SQLite implemented versus future services).
5. If extensions arrive, inspect branch/contracts and integrate only tested work;
   rerun affected final checks. Freeze source/settings by 9 November where feasible.
6. Return portable evidence and prose to the report/LaTeX chat by 10 November;
   final checks/submission target 11 November. 12 November is not assumed available.

The TODO assigns Rabbi offline/final integration, one partner extraction, one
partner diarization and all members evaluation evidence. These assignments do not
change the user's report-first instruction or authorize unrelated development now.

**Recommended next small milestone:** finalize the Chapter 7 outline and formal
manual test-case sheet, then execute a recorded online baseline walkthrough. That
provides actual screenshots/outcomes before filling Chapter 9 quantitative tables.
