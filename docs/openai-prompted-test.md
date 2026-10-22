# Default and prompted transcription comparison

For the current standalone English-translation milestone, see
[saved transcript translation](translation-test.md). Dictionary expansion is on hold.

For the next standalone step on saved results, see
[terminology normalization test](normalization-test.md).

**Current experiment:** The user preferred the first prompted result, so the
exact original prompt is restored in `backend/prompts/urdu_punjabi_transcription.txt`
and is again the CLI default. Test the new pure-English recording with the command
below and no prompt flags. The console must show `Prompt: ORIGINAL (restored)`.
Remove any previous `--prompt-file` option to avoid overriding this selection.
The original prompt is loaded unchanged, including its Urdu/Punjabi context.

**Earlier English-first experiment:** Test the English-first prompt by appending
`--prompt-file backend/prompts/english_first_mixed_script.txt` to your previous
successful command, replacing any earlier `--prompt-file` selection. This prompt
is entirely in English, leads with English preservation for words and sentences,
then restricts Urdu/Shahmukhi script rules to the corresponding language portions.
It contains no Urdu-script examples or glossary. Use the same recording; review
actual English retention, Urdu script and meaning before accepting the result.
This is a new candidate to evaluate, not guaranteed compliance.

**Earlier short-prompt experiment:** Test the short English-only prompt by appending
`--prompt-file backend/prompts/mixed_script_minimal.txt` to the same successful
audio command. It assigns English to Latin letters, Urdu to Urdu script and Punjabi
to Shahmukhi, without a glossary or repeated Urdu examples. Keep the same Urdu-English
recording and compare English phrases and Urdu script with the default control.
The console should show `Prompt: enabled from file`; each run saves its exact prompt.

**Unprompted control:** Append `--no-prompt` to explicitly send no prompt. The console must
show `Prompt: NONE (default model behavior)`. The request omits the prompt field
entirely and supplies no language hint. Metadata records `prompt_enabled: false`
and `prompt_sha256: null`; no `prompt.txt` is written for this run.

Use `backend/check_openai_transcription.py` to test **gpt-4o-transcribe** on the
same recording used for the diarization experiment. This is a separate standalone
experiment; the app and `check_openai_diarization.py` are unchanged.

From `pulsepak-transcriber/`, replace the quoted example path with your actual
recording path (Windows: right-click the recording and choose **Copy as path**):

```powershell
.\backend\.venv\Scripts\python.exe backend/check_openai_transcription.py --audio "C:\actual\path\to\recording.wav"
```

Enter your API key in the hidden terminal prompt. An existing `OPENAI_API_KEY`
environment variable is also supported. The script uses the existing environment's
`httpx`, makes one potentially billable request, and never retries automatically.
Add `--dry-run` to validate the file and inspect the prompt without a key/network.
On terminals without Urdu encoding support, dry-run text may show Unicode escapes;
the request and saved files still use the actual Unicode prompt.

To explicitly repeat a previous prompted experiment, append
`--prompt-file backend/prompts/urdu_punjabi_transcription.txt` (also the current default).
The original prompt is loaded from
[`backend/prompts/urdu_punjabi_transcription.txt`](../backend/prompts/urdu_punjabi_transcription.txt).
It asks for Urdu in Urdu script, Punjabi in Shahmukhi with its original wording,
and spoken English in English. It asks to preserve sequence, numbers, negations,
and repetitions, avoiding translation, paraphrasing, invented words or role labels.
These are instructions to evaluate, not guarantees of accuracy.

The previous medical-spelling revision (retained in old run outputs) separated
Urdu/Punjabi script from English Latin letters and provides conditional spelling
examples such as Urology, department, surgery, check-up and admit. Examples are
not words to insert; native terms such as گردے must not be translated into English.
The user reviewed the first prompted result against the audio and accepted its
Urdu-like Punjabi phrasing. Preserve meaning; dialect purity is not an acceptance
gate. On retry, check English term spelling and that the otherwise accepted text
has not acquired omissions, additions or changed numbers/negations.

This request uses `response_format=json` and an optional `prompt`, with automatic language
detection. Do **not** append `--language ur` to this script: the experiment tests
the new model and script guidance without the unsuccessful Urdu input hint.
The request has no diarization chunking or timestamp options. Request support was
checked against the [official transcription API reference](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create).

Each run saves a new folder under ignored `outputs/openai-transcribe/` containing:

- `raw-response.json`: returned JSON without text rewriting.
- `transcript.txt`: returned transcript in UTF-8.
- `prompt.txt`: exact prompt sent, unless `--no-prompt` is supplied.
- `metadata.json`: model, request time, usage where supplied, prompt enabled flag and optional prompt hash.

Compare against the earlier files under `outputs/openai-smoke/`: script
consistency, preserved Punjabi grammar, English terms, word order, omitted or added
words, and numbers/negations. Listen to the audio to assess correctness; consistent
script alone is insufficient. The model produces no built-in speaker segments in
this test. Evaluate speaker separation separately after reviewing transcription.
