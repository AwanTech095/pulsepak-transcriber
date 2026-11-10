# Clinical draft review and approval

Clinical draft is now its own sidebar page at `#clinical`, using the current
navy/blue workspace design. Reviews links to it without embedding the draft below
the transcripts. It loads saved extraction results, so the user-verified backend
sample does not need to be regenerated.
Model names and internal workflow explanations are not shown as product captions.

## Start and use

Restart the backend from the repository root with the existing backend/.env key:

```powershell
.\backend\.venv\Scripts\python.exe backend/run_main_app.py
```

In another terminal:

```powershell
cd frontend
npm.cmd run build
npm.cmd run preview -- --port 4173
```

Open `http://127.0.0.1:4173/#clinical`. Reload online to obtain the current complete
service-worker release. Do not clear IndexedDB or browser storage to update assets.
`npm.cmd run dev` is also available for online development on Vite's default port;
offline shell behavior is tested using the full production build.

1. Open Clinical draft in the sidebar and select the previously tested recording
   from the Recording selector. Its saved draft should load directly. Reviews also
   has an Open clinical draft shortcut; View transcript returns to the transcript.
2. If no extraction exists, review/save/approve both transcripts, then click
   **Generate clinical draft**. This makes one paid extraction request only.
3. Choose a section in the section navigation. Read its compact rows, then click
   Edit on an item to expand its fields. Done collapses the editor; it does not
   save. Additional details keeps optional context/missing fields out of the main
   view. Existing evidence is retained internally, not rendered as English quotes.
4. Click **Save clinical draft**. A new saved clinical version is created; model
   output and earlier versions are retained. Saving/approval do not call the model.
5. Click **Approve clinical revision**. Only the current saved version is approved;
   unsaved edits must be saved first. Transcript approval remains separate.
6. Use Clinical revision to inspect earlier content read-only. Extraction selects
   older runs, also read-only when superseded. Current saved revision returns to
   editing. Version controls and the review event log are inside Version history.

## Editing and review rules

- Empty groups indicate no recorded extracted items, not an explicit denial.
- Nullable medicine fields remain unknown when blank. The client maintains missing
  flags for those fields and measurement units before saving; the backend validates
  the flags again. No name/dose is guessed.
- Stored evidence quotes must match the saved English text exactly. The UI computes
  Unicode code-point offsets from unique quotes; missing/repeated quotes prevent
  saving. This compact page does not expose quote editing or add unsupported new
  items without source evidence. Existing item corrections and removals retain
  unchanged evidence on all remaining items. Quote validation remains enabled.
- Facts can be corrected by the reviewer, but literal evidence validity does not
  prove semantic correctness. Negations, attribution and omissions need review.
- Clinical edits remain local until saved. Refresh/close warns about unsaved work;
  recording switches and history changes ask before discarding edits. Local edits
  are not durable offline clinical-record storage.
- A remote saved version does not overwrite unsaved local edits. Writes/approval
  are blocked on conflict until the reviewer compares and reloads.
- Generate, save and approve require online backend access and a saved approved
  current input. Read-only history may still be viewed while connected even when
  the current transcript is unapproved. Unsaved transcript changes block writes.
- Clinical editing/approval applies to the latest completed run only. New input
  produces a fresh unapproved draft, without inheriting any earlier approval.
- Editing a saved approved clinical draft clears its approval. Editing either
  transcript clears current clinical approval in the same SQLite transaction and
  leaves prior events/content in history. Old-input drafts remain stale even when
  the newly edited transcript is approved again.
- Failed extraction offers an explicit targeted Retry extraction action. Polling,
  saving, approving, switching views and reload do not start paid requests.
- Confirmed recording deletion also removes clinical versions/state/events.

This is local prototype approval, not authenticated clinician identity, clinical
validation, EHR publication or FHIR integration. Existing transcript exports still
export transcripts; clinical export was not added in this milestone.

## API writes

PUT `/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/review` with clinical
`base_version`, `transcript_base_version`, and the complete agreed ClinicalContent
object under `content`. See the schema fixtures for the content structure.
POST the corresponding `/approve` endpoint with:

```json
{"base_version": 2, "transcript_base_version": 4, "revision": 2}
```

Versions are illustrative; use the current returned values. Clinical base_version
is independent of the transcript's review_version. Save/approval checks current
input, latest run and both optimistic versions in one SQLite transaction. Invalid
content/evidence returns 422; stale state/input/historical writes return 409.
Unchanged clinical saves preserve existing approval. GET `/revisions` returns
immutable content snapshots and review events. No client-provided approval status
or provider provenance is accepted on a save.

## Acceptance walkthrough

| Case | Expected result |
| --- | --- |
| Load previous successful backend extraction | Existing draft appears; no new model request |
| Correct a value, save and refresh | New clinical revision persists; original model version remains in history |
| Approve saved clinical revision | Exact version is marked approved, independently of transcript approval |
| Edit an approved draft, then save | New clinical version needs fresh approval |
| Select earlier clinical revision | Read-only historical content; current approval is not shown as that revision's approval |
| Edit source transcript only, save, reapprove it | Previous clinical approval stays cleared and its draft stays stale |
| Generate from newly approved input | New run/draft, no inherited clinical approval; previous history remains |
| Two tabs save from the same clinical version | One save wins; the other retains local edits and reports conflict |
| Edit a field with evidence hidden | Saved content retains its exact supporting evidence |
| Disconnect while editing | Local text retained; saves/approval disabled; close/refresh warns |
| Switch recording with unsaved clinical edits | Confirmation protects local edits |
| Restart backend and reopen | Saved clinical versions, approval and events survive |

Automated coverage includes real SQLite transactions with mocked provider HTTP,
frontend reducer/API/SSR tests, offline/service-worker regressions and the production
build. No paid request or real patient data is used by these checks. Actual browser
interaction/visual QA could not run: native Computer Use pipe and browser access
host are unavailable in this session. The new integrated browser walkthrough has
not yet been accepted by the user; prior successful standalone/backend review.html
checks are separate evidence.

## 10 November acceptance update

The user reports all earlier integrated functional walkthrough checks passed on
their recording. The compact separate-page redesign above is a new presentation
change and still awaits visual acceptance. Evidence storage/validation and backend
behavior are unchanged. All 48 frontend tests and the production build pass.
Browser inventory again reports no browser access host/native connection, so
interactive visual QA could not be run in this session.
