# Backend milestone: versioned review and approval

User verification update: user confirmed the review/approval behavior works as
intended and authorized export finalization. That later module is documented in
[saved-revision exports](backend-versioned-export.md).

18 October 2026. Implemented for the text-only local prototype. No diarization,
speech prompt/model change, export redesign or recording lifecycle work.

## Behavior

- First review access creates revision 1 from the currently saved source/English.
  This is a baseline snapshot, not reconstructed historical edits.
- Each changed save appends a revision with both texts, timestamp, origin and
  content hash. Provider originals/evidence are unchanged.
- An unchanged save does not create another revision or clear approval.
- Approval is a separate request for a specific current saved revision. Unsaved
  text cannot be supplied in that approval request. Both texts must be nonblank.
- Saving changed text after approval clears current approval and appends a new
  draft revision. Earlier approval/invalidation events remain in history.
- `review_version` is the concurrency token. It increases for a changed save or
  new approval; `current_revision` increases only for changed text. Both save and
  approve must send the token loaded with the editor. Stale requests return 409.
- Revision, event and current-job updates share a SQLite `BEGIN IMMEDIATE`
  transaction. A failed write rolls back all changes; concurrent connections
  cannot both save against the same version.

Snapshots/events are append-only through these application endpoints. They live
in `transcript_revisions` and `transcript_review_events` in the existing jobs
database. There is no new API billing for reading, saving or approving reviews.
Local approval remains prototype review without authenticated clinician identity.

## Existing recordings

Audio, provider results and current corrected texts are retained. First access to
a ready legacy job imports its current saved text as baseline revision 1. Earlier
overwritten edits cannot be recovered. If it had an old unversioned approval,
`legacy_approved_at` preserves its timestamp, but current status becomes
`needs_review`: approve the saved revision again under the new contract. A visible
notice explains this and disappears after renewed approval. Initialization is
idempotent; it does not add a baseline on each read.

## API contract

`GET /api/jobs/{id}` and the job list include `current_revision`, `review_version`,
`approved_revision` and `approved_at` for reviewable jobs. Config advertises
`review_schema_version: 1`.

Save a draft with `PUT /api/jobs/{id}/review`:

```json
{"base_version": 1, "original_text": "Reviewed source", "english_text": "Reviewed English"}
```

Use the returned version/revision in `POST /api/jobs/{id}/approve`:

```json
{"base_version": 2, "revision": 2}
```

Numbers above are examples, not fixed values. Missing/invalid tokens and extra
fields return 422. The old combined `approved` field on PUT is rejected rather
than silently ignored. A request for a noncurrent revision returns 409.

`GET /api/jobs/{id}/revisions` returns snapshots and chronological events plus
current version/approval pointers. This endpoint lets backend/partner UI work
inspect history; a full history browsing screen is not part of this milestone.

## Minimal existing editor adaptation

Existing Save draft now sends its loaded token. Approve saved revision is disabled
while edits are unsaved or a newer review has been detected. Polling does not
overwrite unsaved text or silently update its token. A stale request leaves local
edits intact and explains the conflict; compare/copy those edits before choosing
Reload saved text (discard local edits). Saving an approved unchanged transcript
keeps the existing approval. This is contract integration, not a wider UI redesign.

## Run and check

Stop the previous backend with Ctrl+C, then from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

If the frontend is not already running, use a second terminal:

```powershell
cd frontend
npm.cmd run dev
```

Open http://127.0.0.1:5173 and select an existing completed recording. No need to
upload/transcribe again. Edit one field, Save draft, then Approve saved revision.
Edit again and save: it must return to awaiting approval with a new revision.
Refresh/reopen to verify persistence. For a conflict check, open the same recording
in two tabs; save in one, then try saving old local text in the other. It should
report a conflict and retain the second tab's edits. Do not use the old frontend
bundle with the new API contract; rebuild or let Vite reload it.

Backend history is inspectable through the revisions endpoint or FastAPI /docs.
Editing source does not automatically retranslate English; review both before
approval. Export remains its existing saved-current-text implementation until the
next separate export milestone.

Validation: 44 selected backend tests passed; all 13 focused versioned-review
checks passed again after the legacy-notice followup. Tests include version
history/restart, stale edits/approvals, concurrent
saves on separate connections, transaction rollback, legacy import and provider
evidence preservation. Frontend TypeScript/Vite production build passed using
`npm.cmd run build`. A live browser walkthrough remains for user verification.
