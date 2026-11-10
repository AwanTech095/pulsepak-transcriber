# Standalone clinical extraction test (milestone 2)

This milestone sends one English transcript to `gpt-4.1-mini`, validates structured
content and evidence, and saves a local review page. It does not re-transcribe,
translate, run diarization, modify the app or create database records. Existing
source/translation prompts are unchanged. Do not interpret this file test as
verification of a saved transcript's approval or as an approved clinical record.

## Start with a synthetic example

From the repository root, check settings without reading a key or sending a request:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_clinical_extraction.py --fixture history --dry-run
```

Then run the same example once (uses API quota/billing):

```powershell
.\backend\.venv\Scripts\python.exe backend/check_clinical_extraction.py --fixture history
```

The command reads `OPENAI_API_KEY` using the existing backend configuration:
process environment first, otherwise `backend/.env`. No key entry in chat or new
configuration is needed. An empty environment variable overrides the file, just
as in the current backend. No API key is read during `--dry-run`.

The fixture option sends only source text, not its hand-authored expected output.
`--fixture plan` is the second synthetic example. Its Medicine A/B labels are
fictional placeholders for software testing, not treatment recommendations.

## Test your saved English transcript

Save just the English conversation as a UTF-8 plain-text file, for example
`outputs/clinical-extraction-input/english.txt`. Do not include export headings,
revision metadata, review instructions, JSON or the source-language transcript.
Review it before running this standalone test. File input has a 30,000-character
limit. The app's saved/approved revision gate will be enforced during integration.

```powershell
.\backend\.venv\Scripts\python.exe backend/check_clinical_extraction.py --transcript "outputs/clinical-extraction-input/english.txt" --dry-run
.\backend\.venv\Scripts\python.exe backend/check_clinical_extraction.py --transcript "outputs/clinical-extraction-input/english.txt"
```

Text is decoded as UTF-8, removing an optional UTF-8 BOM only; CRLF/newlines and
whitespace are preserved. Hashes and offsets refer to this decoded exact text.
Use `--timeout 300` if needed (1–600 seconds). Raising timeout does not cause retries.

## Saved output and review

Each non-dry run creates a unique directory under ignored
`outputs/clinical-extraction/<UTC-time>-<id>/`:

| File | Meaning |
| --- | --- |
| source-transcript.txt | Exact decoded English input |
| request.json | Request, prompt and wire schema; no Authorization header/key |
| metadata.json | Input/prompt/schema hashes, model, timing, request ID, available token usage and status |
| raw-response.txt | Raw HTTP response when a response was received, with the supplied key defensively redacted |
| raw-response.json | Parsed raw response if valid JSON; retained even if content is rejected |
| validation.json | Passed/rejected structural/evidence checks; success includes per-group item counts |
| extracted-content.json | Canonical content with local evidence offsets, only after all checks pass |
| review.html | Read-only grouped output beside exact evidence and source, only on success |

Open `review.html` locally and compare with the input. Check omissions as well as
wrong additions, negation, uncertain answers, medicine details, quantities,
historical versus planned actions and clinician attribution. For fixtures, compare
facts with `backend/tests/fixtures/clinical_extraction/<name>.json`; exact wording
or field names need not match for equivalent facts. This is manual quality review,
not an automated accuracy score. No frontend server is required to open the file.

Metadata labels input `standalone_unverified_english_text`, with
`database_approval_verified=false` and `semantic_accuracy_verified=false`.
The CLI publishes content only, not the ClinicalDraft envelope claiming an approved
input revision. Backend-owned provenance will be populated from real database
state during the next integration milestone.

## Evidence and failure handling

The wire schema is derived from ClinicalContent, with evidence reduced to a quote.
Local code requires each exact quote to occur once, then calculates Unicode
code-point offsets and validates the accepted canonical contract. Missing or
ambiguous quotes reject the run; there is no fuzzy matching, first-match fallback,
silent semantic repair or automatic paid retry. Extend a repeated quote with
adjacent text to disambiguate it in a future manually initiated rerun.
Null medication fields must be named in missing_details, as must an unknown
measurement unit; blank medication-detail strings are rejected rather than
treated as known values. These are mechanical checks, not clinical verification.

Refusal, truncation, malformed JSON, duplicate JSON keys, invalid schema, bad
evidence, HTTP failures and network errors are reported separately by stable
failure codes. Inspect saved raw response/validation before explicitly rerunning.
An interrupted/failed request may have been billed. Token usage is recorded when
available; no hard-coded cost estimate is presented as an invoice.

Passing checks means schema/literal evidence validity only. It does not prove
clinical truth, correct attribution, negation handling or completeness. No clinical
approval or record publication occurs here. Outputs contain consultation text;
keep real runs under ignored local outputs, not tracked test-fixture folders.

## Validation and API references

Offline checks (mock HTTP only, no credentials or billing):

```powershell
.\backend\.venv\Scripts\python.exe -m pytest backend/tests/test_clinical_schema.py backend/tests/test_clinical_extraction.py -q
```

Request format and refusal/incomplete-response handling follow
[OpenAI Structured Outputs](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat).
The selected model's documented feature support is on
[GPT-4.1 mini](https://developers.openai.com/api/docs/models/gpt-4.1-mini).
Real account access and extraction quality still require the user's live test.

User reported the standalone result looks good. The next milestone's approved-input
generation/storage is now implemented separately; see
[backend instructions](backend-clinical-extraction.md). Clinical editing/approval
and frontend integration are now implemented; see [the review walkthrough](clinical-review-ui.md).
This standalone CLI continues to operate on
unverified file input and does not bypass the backend's approval gate.
