# Existing-transcript speaker/time alignment test

## Reviewed result: exact-selection sample passed

User saved transcript-alignment-review.json in run 20261018T111913Z-eb3dedca.
Verified on 18 October 2026: all 18 expected turn IDs confirmed, no notes, no
model uncertainty flags, matching reference hashes, exact source/English
reconstruction, byte-identical reference/reconstructed files and assignments
reproduced from the saved raw response. Saved review-verification.json separately
with review/assignment hashes and confirmation counts. The existing automated
checks' false speaker-verification fields predate user review; they remain
immutable evidence. User confirmation is recorded in the separate audit artifact.

This is a successful human-reviewed sample, using corrected boundaries. It does
not establish general automatic timing or word-level accuracy. No need to repeat
this sample's listening review. Next direction is stepwise backend integration
with editable timing/roles, preserving accepted text and versioned edits. No
backend integration has been implemented by this verification step.

## Current revision: exact phrase selection

The first numeric-index trial placed words in adjacent turns inconsistently.
Adding one to every boundary would break some correct assignments. The new trial
asks for exact existing source/English phrases instead of numeric boundaries.
Code checks their consecutive word sequences against each original, then derives
character spans itself. Whitespace in the model copy may vary, but final output
always uses original text/formatting. Changed, skipped, duplicated or extra words
are rejected. This protects wording and coverage, not semantic speaker accuracy.
The old diagnostic response is retained. Revised live matching passed user review; 25 focused
alignment tests passed after this revision.

## Live result and missing-page fix

The prepared run received a saved response, but its last source/English boundary
was 134/136 instead of required 135/137. Full-coverage validation rejected it;
the original implementation stopped without writing review.html or explaining
the validation reason. It now writes an explicitly rejected diagnostic review.html
and validation.json showing unmatched text and candidate assignments. It does not
silently extend boundaries or mark the proposal accepted. The saved response was
reprocessed locally to create that page, with no new API request. All 18 alignment
tests passed after adding the missing-page regression check. Existing source and
English references remain unchanged. The workflow has not passed quality review.

Do not blindly rerun this paid test: --resume reuses the same rejected response.
The page in this run is diagnostic, not the successful output described below.

18 October 2026. User approved the intended doctor view: source/English conversation
labelled by speaker and interval, with playback. This standalone test replaces the
failed short-clip retranscription trial. Main backend/frontend remain unchanged.

## Run this prepared sample

From pulsepak-transcriber:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_transcript_alignment.py --resume outputs/transcript-alignment/20261018T111913Z-eb3dedca
```

Enter the API key invisibly if prompted, or use OPENAI_API_KEY already set locally.
This makes ONE text-only gpt-4.1-mini request, using API quota/billing. It sends
the existing source, existing English and diarization text anchors, not audio.
No retranscription or retranslation. Do not put a key in source/commands/notes.

Open review.html in that run folder after completion. There are 18 merged speaker
turns from the same 23 reviewed segments. Each card shows:

- The manually assigned role, speaker ID, interval and turn ID.
- A local clip playback control.
- The exact assigned slice of original source and existing English.
- An uncertainty note if present, a confirmation checkbox and a note field.

Listen to each turn. Especially check 007 (age), 009 (location), 010 (occupation
question) and 016 (admission question). Words cannot be rewritten by this test,
but they can still be assigned to the wrong turn. Check English and source against
the audio independently, not just whether their combined documents match.
If correct, check the confirmation; otherwise leave unchecked and add a note.
Download transcript-alignment-review.json into the same run folder and report
completion. Checks/notes are not autosaved; export before closing.

## How it works

The model selects exact source and English phrases. Code locates their words
consecutively in immutable snapshots, derives boundaries, validates ordered unique
turn IDs, monotonic in-range boundaries, full coverage and exact reconstruction
of BOTH texts. Model output cannot replace speaker/time fields. Paragraph index
is not used to assign turns. Empty spans and overlapping speech force uncertainty.
Roles are reviewer annotations, not inferred professional identity.

The API uses a strict JSON Schema, documented at
https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat
Schema compliance alone does not establish accurate speaker/text attribution.

Output includes assigned-turns.json (character spans, exact text, inherited times,
speaker and ambiguity flags), validation.json, original snapshots, reconstructed
copies, exact request/prompt, raw-response.json, state.json and review.html.
Snapshots, prompt and request are hash-checked on resume. Original files untouched.

Resuming a completed run uses its saved raw response with no new call. A pending
request with unknown outcome is never automatically resent; inspect saved files
before another paid request. Refused, truncated or invalid output is not accepted
as aligned text. Translation pricing estimate uses the existing gpt-4.1-mini token
rates and saved usage; it is an estimate, not a billing statement.

## Reproduce preparation

The prepared output is ignored/local. To recreate it on this machine:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_transcript_alignment.py --audio "C:\Users\User\Downloads\dummy-rec1_wqgtgom3.wav" --intervals outputs/diarization-review/20261017T184010Z-80fd249f/reviewed-intervals.json --diarized-response outputs/openai-smoke/20261016T184154Z-708d67e3/raw-response.json --source outputs/openai-transcribe/20261016T213504Z-1100f7ad/transcript.txt --english outputs/translation/20261017T172848Z-b46c5a2b/english-transcript.txt --prepare-only
```

Audio and diarization hashes must match the saved reviewed manifest. This pilot
requires the original PCM WAV and saved evidence; arbitrary format processing is
later backend work. --prepare-only reads no key and makes no network request.
Use the printed output directory for --resume.

## Completion boundary

Preparation, code validation, revised live matching and user listening review are
complete for this sample. The run uses human-reviewed boundaries to isolate text
matching. If usable, check --timing provider in a separate prepared run before
claiming automatic-boundary quality. The model only proposes a text assignment;
times are inherited speaker intervals, not forced alignment or word timestamps.
Genuine simultaneous speakers are not separated. Do not claim success merely
because preservation checks passed. Main-app integration follows pilot review.
