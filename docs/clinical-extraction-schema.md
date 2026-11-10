# Clinical extraction: schema and examples (milestone 1)

Milestone 1: a strict Pydantic contract and two hand-authored synthetic examples.
Milestone 2 adds an isolated request/validation CLI; see
[standalone test instructions](clinical-extraction-standalone.md).
Milestone 3 adds approved-input backend generation and SQLite storage; see
[backend instructions](backend-clinical-extraction.md). Milestone 4 adds
[clinical editing/approval and frontend integration](clinical-review-ui.md).
Examples demonstrate the intended output; they are not measured model results.

## Storage

For this milestone, examples and their source text live in
`backend/tests/fixtures/clinical_extraction/`. No real consultation is included.
The generated JSON Schema is `clinical-draft.schema.json` in that directory;
the Python source of truth is `backend/main_app/clinical_schema.py`.

Backend integration uses the existing default database
`data/main_app/jobs.sqlite3` relative to the repository root (a custom data directory
changes this path). `clinical_extraction_runs` and `clinical_draft_revisions` store
runs and immutable initial drafts, associated with job ID and the exact approved
joint transcript revision. `clinical_reviews` and `clinical_review_events` now keep
separate version/approval state and immutable event history. Actual drafts/data remain ignored local data, not Git
fixtures. Earlier discussion's `backend/data/...` path was inaccurate; the app's
ROOT resolves to the repository root.

## Contract

`ClinicalContent` is the model-output contract. All twelve groups must exist:
patient_information, presenting_complaints, symptom_details, medical_history,
surgical_procedure_history, medications, allergies, measurements,
examination_findings, stated_assessments, investigations, instructions_follow_up.
An empty group means no supported item was extracted, not a negative finding.
Basic information can include explicitly stated name, age, occupation, residence,
marital status or background. It does not create or match a patient registry.

Facts use a descriptive `field` plus a source-faithful English `value`. Symptoms
can have separate duration, frequency, severity, location and trigger facts. The
fixed groups bound the initial contract; field names within a group remain open
to accommodate different consultations without a urology-only questionnaire.

Every item includes `assertion` (present/denied/uncertain/not_applicable), optional
explicit `context`, at least one evidence span, and `missing_details`. Use
not_applicable for demographics or other facts where clinical assertion does not
apply. Denied facts must be explicit denials; missing information is not denied.

Medication fields: name, description, dose, unit, route, frequency, duration and
use (reported_history/explicit_plan/uncertain). Unknown details are JSON null;
list missing details needing clarification. Historical medicines are not orders.
Do not resolve an unnamed medicine to a guessed product.

Measurement fields: name, value, unit and source
(patient_report/chart_mentioned/clinician_stated/uncertain). Values are strings
to preserve ranges and precision; do not convert units. Unknown unit stays null.
An examination announced for later produces no examination findings. Only include
explicit assessments, tests, instructions or follow-up; no inferred diagnosis,
calculated questionnaire score or treatment recommendation.

`ClinicalDraft` wraps content with schema_version=1.0, status=draft and provenance:
job_id, transcript_revision, input_kind=approved_english_translation,
input_sha256, extractor and prompt_version. These are backend-owned fields, not
accepted as model-generated truth. Fixture metadata uses synthetic IDs and
hand-authored extractor/prompt labels; it is not a production provider configuration.
The canonical artifact continues to use status=draft; API review_version,
draft_revision, approved_revision and approved_at describe local approval separately.
Historical content is never rewritten to change its approval status.

## Evidence and validation

Evidence has an exact quote and start/end offsets in the unchanged saved English
text: zero-based Python Unicode code points, end exclusive. JavaScript uses UTF-16;
convert explicitly before later UI highlighting. Source SHA-256 uses UTF-8 bytes,
without whitespace or newline normalization. Quotes are translation evidence;
they do not establish source-language alignment or audio timestamps.

Validation rejects missing/extra fields, invalid assertion values, type coercion,
empty evidence, invalid spans, mismatched quotes and changed source hashes.
Span/hash validation is an explicit step after structural model validation.
It does not establish correct negation, attribution, completeness or clinical truth.
Those require extraction instructions, focused quality tests and human review.
Approval/current-revision checks must be enforced against database state later;
an input_kind label or hash alone does not prove approval.

## Examples and next step

`history.json`: synthetic symptoms, explicit diabetes denial, unspecified reported
medicine, chart-mentioned value, missing allergies and examination not yet done.
`plan.json`: synthetic explicit medicine instructions and follow-up, uncertain
allergy history and an explicitly stated examination finding. No real patient data.

Run offline checks from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_clinical_schema.py -q
```

The standalone extraction request uses a quote-only wire variant of this content
contract, followed by deterministic quote-location assignment and validation
against the unchanged canonical schema. No model-provided offset is trusted.
See the standalone instructions for comparison with these expected facts.
Backend generation/persistence and stale-input detection are now implemented.
Editable draft review, separate clinical approval and UI integration are now
implemented. Browser acceptance remains pending. No automatic paid retries are added.
