# Recording lifecycle: explicit deletion and retention

18 October 2026. User reports export module works after most supplied checks and
authorizes this next module. Scope is local recording management, not diarization
or the remaining end-to-end reliability milestone.

## Retention policy for this prototype

Keep server audio, job/provider results, saved transcript revisions and approval
events until the user explicitly deletes that recording. There is no scheduled
expiry and no automatic removal after approval, export, failure or restart.
`GET /api/config` exposes `retention_policy: manual_until_deleted` and
`automatic_expiry: false`; the editor displays this rule.

This is an explicit prototype retention choice, not completion of the report's
integrated clinical retention/cleanup policy. No patient/FHIR publication event
exists in this standalone flow. Deployment retention still needs instructor/
clinical agreement in the later integrated system.

## What deletion does

The selected recording's stored UUID audio file is removed. Its job (including
provider originals/results), transcript revision rows and review events are then
removed from the working database. A minimal UUID/deletion-time marker remains,
with no transcript, filename or provider data, to prevent stale offline upload
copies from silently recreating the same recording ID. Repeated deletion of that
ID is idempotent. An intentional new recording/upload uses a new UUID.

Deletion applies to the main app's store (`data/main_app`), not the original
uploaded source file, downloaded exports, backups or earlier standalone test
output folders. SQLite row deletion is logical removal, not forensic secure erase
of database pages/backups. No automatic sweeping of unrelated project files.

## Request and safeguards

```text
DELETE /api/jobs/{id}
Content-Type: application/json
```

```json
{"confirm": true, "base_version": 4}
```

Use the loaded review token if one exists; an unversioned waiting/failed job uses
null. Confirmation must be a true boolean. Stale tokens return 409. Queued,
processing or actively deleting jobs cannot be deleted. The UI also blocks
deletion while local text is dirty/stale and asks for explicit confirmation that
includes transcripts/history. It releases its own audio player before cleanup.

Deletion intent is persisted before file cleanup. Review/save/approve/export and
processing retries cannot operate on a deletion-pending/cleanup-failed item.
The only unlink target is the validated UUID/allowed-extension path inside the
app store, with no link following or recursive removal.

On success: `{ "id": "...", "deleted": true }`, and the item disappears from
the list. Job/audio/history/export endpoints return 404 afterward. Re-uploading
the old UUID returns 410 without invoking a provider. The current browser removes
its queued copy after deletion; another browser's stale queued upload receives
410 and discards that copy during sync. Other recordings are unaffected.

## Cleanup failures and restart

If unlink or database purge fails, return 503 and retain the item as
`cleanup_failed` with a safe error and attempt count. The UI offers Retry deletion.
Revision/event/database removal is transactional: partial database deletion rolls
back. If audio was already removed before a database failure, retry treats missing
audio as cleaned and finishes the database purge. It never claims audio removal
can be undone. If the app stops mid-delete, restart marks the stored intent as
cleanup_failed and requests explicit retry rather than deleting automatically.

## Missing audio without a deletion request

Job list/detail and review responses include `audio_available`. Missing audio
returns a clear 404 on playback and a visible UI message. Existing completed
source/English review, approval, revision history and exports remain usable.
Partial data on failed jobs remains in the job result. Processing/retry is blocked
without audio; no paid request is sent. A queued worker checks audio again before
calling the provider. Explicit deletion can still remove an item whose audio is
already missing.

## User browser check

Restart the backend and refresh the existing frontend. Use a disposable existing
test recording; keep any sample needed for the advisor demo.

1. Select the item, click Delete recording and transcripts, then Cancel. It must
   remain usable with its transcript/history unchanged.
2. Click again and confirm. It must disappear from the list. Refresh/reopen: it
   must stay absent, and its old detail/export links must return not found.
3. Check another recording is unaffected and still reviews/exports normally.
4. If you have a failed/waiting test item, deletion should work there too.
5. Dirty edits require saving or explicit reload before the delete button enables.
   Queued/processing items show a disabled delete action.

Do not manually remove important audio to test failures. Automated temporary-store
tests cover missing files, file locks, interrupted cleanup and database failures.
No live recording was deleted by the assistant. Review/export/delete actions make
no OpenAI calls; a new upload would still trigger the normal paid processing flow.

Validation: 68 selected backend checks passed, including earlier source/English,
review and export regressions. TypeScript/Vite production build passed. Browser
confirmation/download behavior still needs the user's walkthrough for this module.
Next separate milestone: reliability and end-to-end acceptance.
