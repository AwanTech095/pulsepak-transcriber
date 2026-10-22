# Step: normalize an existing transcript

**17 October direction:** Further dictionary expansion is on hold while evaluating
the user's proposed English translated transcript alongside the original source.
This experiment and its outputs are retained for comparison. See readme_chat.md
for the report mapping and the distinction between immutable raw output, editable
source revisions and a separately editable, source-linked translation.

The transcription model and app are unchanged. This separate experiment uses a
saved `transcript.txt`, so there is no need to transcribe or upload audio again.

From `pulsepak-transcriber/`, run this exact command to test the saved Urdu-English
recording that demonstrated the spelling problem:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_transcript_normalization.py --transcript outputs/openai-transcribe/20261016T214416Z-5e1c5eff/transcript.txt
```

Enter your API key privately at the hidden prompt. The existing `OPENAI_API_KEY`
environment variable is also supported. This makes one text-only request to
`gpt-4.1-mini`, with no automatic retries, and uses your API quota/billing.
No key is written to files. Model access and live suggestion quality still need
checking with your account. Add `--dictionary-only` to run offline without a key.

The fixed workflow:

1. Load the original UTF-8 transcript without modifying its file.
2. Match whole phrases in `backend/terminology/english_terms.json`, preferring
   longer variants. Apply only those curated mappings to a separate copy.
3. Give that copy to the text model with
   `backend/prompts/normalize_english_terms.txt`. Ask for exact spelling-edit
   proposals, not a rewritten transcript. The prompt excludes native-language
   translations, name/dose changes and reconstruction of translated sentences.
4. Check proposal source matches, ambiguity, overlaps, format and protected
   numbers/negations. **All new model suggestions remain review-only**, even when
   these structural checks pass. The code cannot prove their meaning or audio
   correctness. They do not silently update the dictionary or formatted copy.

Every run saves a new folder in ignored `outputs/normalization/`:

| File | Meaning |
| --- | --- |
| `raw-transcript.txt` | Copy of the input text |
| `formatted-transcript.txt` | Text with dictionary replacements only |
| `applied-changes.json` | Every applied source span, original and replacement |
| `model-suggestions.json` | Extra suggestions labeled `needs_review` or `rejected` |
| `model-response.json` | Raw successful API response, if a request succeeded |
| `dictionary.json`, `prompt.txt` | Exact configuration used |
| `metadata.json` | Source/output/config hashes, model status, usage and timing |

Dictionary span positions refer to the raw transcript; suggestion positions refer
to the dictionary-formatted copy. Text outside applied spans remains unchanged.
The model receives only that transcript copy, not the audio or API key in messages.
This is formatting of represented English loanwords, not proof that those words
were spoken in English. It cannot restore omitted speech or reverse a translated
sentence reliably. Names, medication spellings and doubtful suggestions require
audio review. Dictionary-only output is also a candidate for review, not an
automatically accepted clinical transcript.

Start by comparing the raw and formatted copies and the nine known replacements
in the saved Urdu-English example. Check native words, names, numbers and negations.
Then inspect the unknown-word proposals, especially any native words incorrectly
suggested for translation. Approve useful spellings only after checking the audio;
expand the dictionary in a later reviewed change. Test the first Punjabi/Urdu clip
and the latest recording with English doctor turns as additional controls.

The first implementation adds no new package dependencies. `httpx` is already in
the existing backend environment. API request format follows the
[official Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).
Structured output constrains response shape, not linguistic correctness.
