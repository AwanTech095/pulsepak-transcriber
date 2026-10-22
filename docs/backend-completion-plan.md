# Current text-only backend completion plan

**19 October frontend update:** supplied ZIP styling is implemented and connected
to these backend modules. Production build, 8 static control-state checks and the
actual frontend API client with synthetic/mock-provider backend passed. Browser
tool unavailable; final visual, offline/microphone and real-recording acceptance
are next. See [frontend walkthrough](frontend-reference-redesign.md).

**Backend implementation ready for frontend phase, 18 October.** Reliability
hardening and 87 selected checks passed, including a mocked synthetic 10-minute
end-to-end flow. See [readiness evidence](backend-reliability-and-readiness.md) and
[frontend API handoff](backend-api-handoff.md). User will provide frontend changes,
then the combined system will be tested on a real recording. This is local
prototype implementation readiness; live acceptance/report-wide work remains.

Latest update: user accepted review/approval and reports export works after most
provided checks. Explicit recording deletion/manual retention/missing-audio
handling is implemented, with a browser walkthrough next. See
[review](backend-versioned-review.md), [exports](backend-versioned-export.md) and
[lifecycle](backend-recording-lifecycle.md). Reliability/acceptance is the next
separate milestone after lifecycle review; do not start it implicitly.

Updated 18 October 2026 after the user withdrew diarization from the prototype.
This is the active implementation order. Earlier speaker/alignment plans are
historical experiments. Report mapping remains in transcriber-report-alignment.md;
deferred report obligations are not marked complete.

## Current working flow

Upload/record audio -> whole-recording gpt-4o-transcribe source -> gpt-4.1-mini
English -> editable source/English -> local review, approval and export.
Accepted prompts, original upload filename handling and backend .env key loading
stay unchanged. No speaker labels, doctor/patient roles, turn timestamps or text
alignment in this prototype. Paragraphs are not verified speaker turns.

## Already implemented

- Supported-file upload, byte/duration validation, stored audio and playback.
- Persistent SQLite jobs/list/detail/status, background processing.
- Source and English API stages, raw provider evidence, prompts/hashes and usage.
- Source checkpoint before translation; manual retry reuses valid paid stages;
  unfinished jobs become failed on restart without automatic resubmission.
- Backend-only key loading from ignored backend/.env.
- Versioned corrected source/English saves, exact-version approval, persistent
  review events and stale-save protection.
- Selected saved-revision TXT/HTML export with draft/current approval/superseded
  status, version/time metadata, preserved Unicode text and stale-download checks.
- Explicit confirmed deletion with protected active jobs, cleanup-failure retry,
  deleted-ID replay protection, missing-audio handling and manual-only retention.
- Accepted live source/English sample and mocked backend checks.

## Remaining backend modules, in order

| Order | Work | Completion check |
| --- | --- | --- |
| 1 | Versioned review and exact-version approval | Preserve saved source/English revisions; reject stale saves; approve a specific saved revision; later text changes require renewed approval; retain provider originals |
| 2 | Export finalization | Export the selected saved revision with draft/approved status and version/approval context; preserve Urdu/English readability; never silently export unsaved edits |
| 3 | Recording lifecycle | Explicit recording/job deletion, documented retention, missing-audio and cleanup-failure handling; no surprise automatic deletion of unfinished work |
| 4 | Reliability and acceptance | Concurrent duplicate upload/retry checks, interrupted upload/job recovery, partial translation failure, statuses/errors, reopen persistence, supported limits and a fresh longer recording through review/approval/export |

Backend implementation for modules 1-4 is complete for the agreed local scope.
User accepted modules 1-2; separate lifecycle browser acceptance is unconfirmed.
Automated backend acceptance passed; final browser/real-recording acceptance is
scheduled after user-provided frontend changes. Table retains acceptance criteria.

Current code limits: 25 MB upload, one-hour decode ceiling and 30,000-character
translation input. These limits do not establish tested support for every file
within them. Longer-recording quality/latency/usage need bounded user-run tests.

## App work after backend

Adapt existing frontend to OpenAI configuration (including stale Gemini badge),
revision-aware editing/approval, statuses/errors, exports and deletion. Verify
microphone controls/consent, mixed-script rendering, playback and the existing
browser offline queue across reopen/reconnect/manual sync. API inference needs
connectivity. Finish repeatable startup/demo instructions and a Git checkpoint.

## Diarization rollback and deferred work

Removed speaker endpoint/configuration, worker, backend provider helper, module
test client and module tests. Restored generic store and standalone diarization
helper changes introduced for the module. Saved jobs/audio/raw evidence and older
standalone experiments remain; no database migration or deletion was performed.
Historical optional speaker fields are not used by the text processing/review/
export flow. No diarization request can start through the main app after restart.

Diarization/timestamps/roles/alignment and the local Sherpa-ONNX candidate are on
hold for later instructor discussion. Live contextual prompts are also deferred.
FHIR, patients/encounters, extraction, shared identity/access, Android, local
Whisper/GPU, public hosting and clinical publication remain separate as agreed.
Local approval is prototype review, not authenticated clinical sign-off. SQLite
and an in-process worker do not fulfill the report's production architecture.
