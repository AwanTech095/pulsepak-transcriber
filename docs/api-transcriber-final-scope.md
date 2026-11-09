# Standalone API transcriber: agreed direction and completion checklist

**22 October decision supersedes the withdrawal below:** advisor/user authorized
a separate experimental GPT diarization service for demonstration. It shows its
own model text/timestamps and user-assigned roles without altering preferred
source/English, approval or exports. See [current guide](experimental-diarization.md).
Automated integration checks pass; live performance remains unaccepted.

**Latest:** agreed local backend implementation is ready for frontend work after
reliability hardening and 87 passing selected backend tests. Final UI/real-audio
acceptance follows user-provided frontend changes. See
[readiness](backend-reliability-and-readiness.md); old next-module notes below are
historical. Deferred features and report obligations remain deferred.

Current status: user accepted export behavior after most supplied checks. Recording
lifecycle is now implemented (explicit deletion, manual retention, missing-audio
and cleanup-failure handling). Its walkthrough is next; reliability/end-to-end
acceptance remains a separate milestone. See [lifecycle](backend-recording-lifecycle.md).

Latest status: user accepted versioned review/approval. Selected saved-revision
TXT/HTML export is implemented, with status/version metadata and stale/unsaved
editor guards. See [export module](backend-versioned-export.md). Lifecycle follows
after its review; older execution-order notes below are historical.

Latest implementation update: versioned review/exact-version approval is now
implemented and checked, with minimal existing-editor integration. User browser
walkthrough is next; export finalization follows as a separate module. See
[review milestone](backend-versioned-review.md) and the active backend plan below.

**LATEST DECISION, 18 October:** user withdrew diarization from the prototype.
The backend speaker integration is removed. Current scope is whole source plus
English, review/approval and export. Follow [backend completion plan](backend-completion-plan.md)
for the active implementation order. Speaker/timestamp/role/alignment directions
below are historical and on hold, not instructions to resume work. The report's
deferred obligations remain open. Next module is versioned review and approval.

18 October 2026. Current implementation baseline for discussion; this is not a
claim that the complete report or the app migration is finished. Requirement
references are in transcriber-report-alignment.md. Earlier crop/retranscribe plans
are superseded by the successful exact-selection sample.

## Settled technical direction

Update 18 October: user chose to continue with the current API setup for the
prototype, discussing alternatives with the instructor later. Backend module 2
now adds an explicit speaker-only stage on existing source/English jobs; live
validation is next. See [module 2](backend-openai-step-2.md). Exact-text assignment
is the following module. Local alternatives remain untested future work.

Earlier discussion: speaker-provider decision reopened; user paused GPT diarization integration and
proposed pyannote plus manual role mapping. No new provider has been installed
or selected yet. Manual roles alone do not detect turns. Pyannote supplies
intervals without text anchors, so existing exact-selection feasibility must be
reassessed with an audio/text alignment bridge; timestamps alone are insufficient.
Source/English module and its accepted prompt/filename configuration remain fixed.

1. Transcribe the complete recording with gpt-4o-transcribe and the exact saved
   prompt from successful run 20261016T213504Z-1100f7ad (dee2ad8b... SHA256).
   Preserve raw provider output and editable source separately.
2. Translate complete source into English with gpt-4.1-mini. Keep both languages;
   no dictionary normalization requirement or guaranteed English loanword spelling.
3. Obtain anonymous speaker intervals using gpt-4o-transcribe-diarize. These are
   estimated intervals; genuine overlap and uncertainty must remain visible.
4. Use gpt-4.1-mini exact-text selection to connect the existing source and English
   to ordered speaker turns. Code locates selections in originals and checks
   unchanged words, order, coverage and unique IDs. Do not retranscribe tiny clips.
5. Doctor view: source/English conversation turns, speaker/role, interval and
   playback, with corrections. Reviewer maps voices to Doctor/Patient/Other/Unknown;
   do not assume identity from acoustic labels or require exactly two voices.

Standalone transcription and translation were tested. Revised alignment sample
20261018T111913Z-eb3dedca was user-confirmed 18/18, with no problem notes; hashes,
reconstruction and raw-response replay passed. It used human-corrected timing.
This supports the chosen prototype direction, not general automatic accuracy.

## What completing the standalone feature still requires

| Area | Required remaining implementation or verification |
| --- | --- |
| Capture and intake | Existing recording/upload/playback; verify consent acknowledgement, controls, limits and supported formats |
| API pipeline | Integrate chosen providers into existing app; persist each stage and turn IDs; keep keys backend-only |
| Review | Editable source/English and speaker/time corrections, visible pending review and uncertain/failed turns |
| Versions and approval | Persistent revision history; approve exact version; later edits invalidate approval; retain provider originals |
| Reliability | Persistent status/errors, controlled stage retries, preserve source if translation fails, restart recovery, duplicate-safe uploads |
| Offline queue | Verify completed recording survives browser reopen/offline use and reconnect/manual sync; cloud inference requires connectivity |
| Export and lifecycle | Export reviewed text with speakers/times and approval/version context; recording deletion and explicit retention behavior |
| Acceptance evidence | Fresh recording through integrated app, saved edits/reopen/approval/export, error/restart checks and measured latency/cost |
| Repeatable setup | Backend/frontend startup documentation and Git checkpoint after implementation/checks |

Some capabilities already exist in the app; they need adaptation or verification,
not a whole new application. Backend module 1 now defaults to OpenAI source and
English with persistent local key loading and source checkpoints. Its mocked
checks passed; one live backend source/English sample was verified on 18 October.
Speaker/assignment integration
and frontend adaptation remain subsequent modules. See backend-openai-step-1.md.

## Boundaries and outstanding decisions

- Core completed-recording workflow is ready for stepwise implementation. Exact
  retention/cleanup rules and operating limits still need explicit implementation
  choices and verification; they are not resolved by the model experiment.
- Report includes live contextual prompts (FR-D05/UC-04). These are a distinct
  unimplemented milestone, explicitly deferred by the user to a later phase;
  this recording-to-reviewed-transcript flow does not
  satisfy that commitment.
- FHIR/patient encounters, extraction, clinical publication, shared identity/access,
  Android, GPU/local Whisper and public hosting remain deferred as discussed.
  Their report requirements remain open for the integrated system.
- Report architecture retains PostgreSQL, separate worker and protected deployment.
  Existing local storage/in-process execution is a prototype baseline, not proof
  of that deployment architecture or its security/performance requirements.
- Local approval is prototype review, not authenticated clinical sign-off.
- User-reviewed sample does not eliminate the need for editable boundaries or
  establish word-level timing. Test automatic boundaries during integrated checks.

## Next implementation milestone

Start with backend full-recording transcription and English translation wired to
the existing job pipeline, preserving provider originals and stage results.
Then add speaker intervals/exact-selection assignment, followed by the doctor
review UI, revision/approval/export and final reliability checks. Complete one
reviewable milestone at a time. Do not restore the entire parked bulk-change stash.
