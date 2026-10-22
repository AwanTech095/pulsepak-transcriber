# Saved-revision exports

User verification update: user reports exports work properly after testing most
provided cases, and authorized the recording lifecycle module. See
[recording lifecycle](backend-recording-lifecycle.md).

18 October 2026. User accepted the versioned review/approval walkthrough and
authorized the next module: export finalization. Diarization remains deferred.

## What is implemented

Download TXT or formatted HTML for a selected saved revision. The filename
contains recording UUID, revision and review status. Each document identifies
the recording, exported revision, current saved revision, status at export,
revision save time, export time and applicable approval/invalidation times (UTC).

The possible status labels distinguish:

- APPROVED: the currently approved saved revision.
- DRAFT: the current saved revision has not been approved.
- SUPERSEDED, previously approved: earlier approval exists, but this revision is
  no longer the current approved version.
- SUPERSEDED DRAFT: an earlier revision that was not approved.

Approval is the prototype's local review approval, not authenticated clinical
sign-off. Downloaded copies record status at export time; they do not update when
the source recording is edited later.

Text comes from the immutable revision snapshot, not the editable job fields,
model output or browser draft. Both transcript bodies and paragraph breaks are
preserved without translation, rewriting or forced reversal of Urdu characters.

TXT is UTF-8 with a BOM for common Windows editors. HTML declares UTF-8, escapes
all source/metadata content, uses paragraph-aware bidirectional layout and
preserves whitespace. It can be opened in a browser and printed. There is no PDF
generation service in this milestone. Documents contain no raw provider responses,
keys or prompts. Responses are downloads with no-store cache headers.

## API

```text
GET /api/jobs/{id}/export.txt?revision=2&base_version=4
GET /api/jobs/{id}/export.html?revision=2&base_version=4
```

Use actual saved revision/version numbers. `revision` selects any existing saved
revision. If omitted, the current saved revision is selected for compatibility.
`base_version`, when supplied, must match the current review token or returns
409. The frontend always supplies the editor's loaded token and explicit selected
revision; it never silently downloads another session's newer text. Unknown
revision/job returns 404, invalid numbers 422, incomplete jobs 409. Review snapshot
and approval context are read in one SQLite transaction; rendering uses that
snapshot even if another save occurs immediately afterward.

Exports invoke no OpenAI requests and do not add revisions or approval events.
First access to an old ready job still uses the review module's baseline import;
old unversioned approval requires renewed approval as already documented.

## Existing editor changes

An export revision selector defaults to the loaded current saved revision and
also offers earlier saved revisions. Download TXT and Download formatted HTML
buttons use that selection. Unsaved local edits disable both buttons; save first.
Stale editor state also blocks export until resolved. Network/server conflicts
show a message and preserve local edits rather than downloading an error body.
No wider history browser or editor redesign was added.

## User check

1. Stop/restart the backend with `backend/run_main_app.py`; refresh the Vite page.
2. Select an existing completed recording. Download TXT and HTML while it is a
   draft. Both must show its saved revision and DRAFT status.
3. Approve the saved revision and download again: APPROVED plus approval time.
4. Type an unsaved edit: export buttons must be disabled. Save it: the new
   revision exports as DRAFT and includes the saved change.
5. Choose the previously approved revision: it must contain its earlier text and
   say SUPERSEDED/previously approved, with invalidation time.
6. Open HTML in a browser and TXT in a UTF-8-aware editor. Compare both languages
   and paragraph breaks. The HTML file is the preferred reading/printing layout.

No fresh audio upload or API billing is needed for these review/export actions.
Tests use temporary databases and permitted synthetic text. Validation: all 56
selected backend checks and the TypeScript/Vite production build passed. Coverage
includes exact Unicode/paragraph preservation, HTML escaping/direction markup,
draft/current approval/superseded labels, stale requests, unknown revisions,
history preservation, restart and consistent snapshots during another save.
Actual browser download/reading verification remains for the user. Next module is
recording deletion/retention, after the user accepts this export check.
