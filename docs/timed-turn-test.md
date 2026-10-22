# Timed-turn pilot

## Live result: accuracy check failed, 18 October 2026

User review and saved outputs show wrong source text in turns 007, 009, 010 and
016 relative to the user-verified whole-recording source. Clips are respectively
1.80, 1.19, 0.71 and 1.45 seconds, with hashes matching preparation. The original
prompt was unchanged. Translation also introduced unsupported meanings: a
birth-year question and an Edhi Foundation patient. Technical execution succeeded;
quality acceptance failed. Context loss is plausible, not proven by agent audio
listening. Do not integrate crop/retranscription as the default.

Replacement test, now implemented separately (live review pending): preserve the successful whole-recording source;
test constrained segmentation of its exact text into diarized turns using full
conversation context and diarized text anchors. Require exact source preservation,
order and coverage, and flag ambiguous assignments for review. These checks cannot
prove speaker attribution. Keep original English intact. Inherited turn timing
remains approximate; no word-level alignment claim. See transcript-alignment-test.md
for the new command; the crop/retranscription command below is historical.

Standalone; the main app is unchanged. Uses the original transcription prompt,
gpt-4o-transcribe audio requests and one gpt-4.1-mini English translation request.
Requires the existing backend virtual environment; no additional dependencies.

## Prepared reviewed-recording run

From the repository folder, run:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_timed_turns.py --resume outputs/timed-turns/20261018T095310Z-89b2e4b9
```

If OPENAI_API_KEY is not already set, it prompts for the key invisibly. Never put
the key in the command or commit it. This run has 18 turns formed from the 23
reviewed segments. It makes 18 audio requests, sequentially, plus one translation
request. No new diarization request is needed. Actual billing comes from OpenAI;
translation estimate and provider usage/request timing are saved where supplied.

The prepared run directory is ignored local output, not distributed by Git.
To reproduce preparation (no key/network), use the matching original PCM WAV:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_timed_turns.py --audio "C:\Users\User\Downloads\dummy-rec1_wqgtgom3.wav" --intervals outputs/diarization-review/20261017T184010Z-80fd249f/reviewed-intervals.json --prepare-only
```

Use the printed directory in --resume. Audio SHA256 must match the manifest.
--limit-turns 4 prepares a smaller first-turn subset; this is not full-recording
evidence. --timing provider uses the original provider times saved in the same
manifest, to evaluate automatic-boundary limitations after the reviewed run.

## Review and evidence

Open review.html in the run folder. Each turn has its own WAV playback and source
and English text, with the inherited absolute interval and speaker/assigned role.
The page is read-only and works locally. Report issues using the turn ID:

- Missing, repeated or misheard speech, particularly very short replies.
- Cut-off words or another voice included at a boundary.
- Translation preserving clinical meaning, numbers and negation.
- Incorrect speaker or uncertain/overlapping speech.

Inspect source-transcript.txt, english-transcript.txt and state.json. Raw responses
and exact prompts are retained. IDs are validated rather than matched by position;
model output cannot supply or overwrite timing or speaker fields. Whole-recording
preferred source stays untouched. Speaker roles came from manual review, not an
automatic doctor/patient classifier. There is no word-level alignment.

Each successful turn is checkpointed. --resume skips completed turns. An uncertain
or failed request is deliberately not resent automatically: inspect saved raw
responses/state first. If translation fails, successful source turns remain saved;
do not start a fresh full run blindly. Do not edit state to bypass request guards
without checking what was already returned and potentially billed.

Success on this reviewed sample establishes turn-text feasibility. Check original
automatic boundaries as well before finalizing the automatic workflow. Genuine
overlap is flagged, not separated into isolated voices. Main-app integration,
editable reviews and broader recording validation remain subsequent milestones.
