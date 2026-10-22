# Step: saved transcript to English

The user selected **gpt-4.1-mini** for this standalone text-translation test.
It uses the original saved GPT transcript, bypassing the paused dictionary workflow.
It does not upload audio, retranscribe, change the app or generate speaker labels
or timestamps. The original transcription model/prompt remain unchanged.

From `pulsepak-transcriber/`, run this exact command on the existing Urdu-English
recording's source text:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_transcript_translation.py --transcript outputs/openai-transcribe/20261016T214416Z-5e1c5eff/transcript.txt
```

Enter your OpenAI key in the hidden terminal prompt. An existing local
`OPENAI_API_KEY` is also supported. The script makes **one paid text request**,
without automatic retries or model fallback. Add `--dry-run` to check the source
and settings without reading a key or sending a request. No new packages needed.

After reviewing that result, use the first Punjabi/Urdu recording as a second test:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_transcript_translation.py --transcript outputs/openai-transcribe/20261016T210637Z-8dd0e760/transcript.txt
```

The English-only translation prompt is loaded automatically from
`backend/prompts/translate_transcript_english.txt`. It requests the complete
conversation in its original sequence, preserving questions, answers, names,
numbers, medication wording, negation and uncertainty. It forbids summaries,
inferred clinical information and invented timing/roles. Source recognition
errors can carry through translation; the translator does not hear the audio.

Each run saves a separate folder under ignored `outputs/translation/`:

- `source-transcript.txt`: byte-for-byte copy of the source file.
- `english-transcript.txt`: complete returned translation, only for a completed,
  nonempty, non-refused response. This remains a draft requiring review.
- `raw-response.json`: successful API response, saved before accepting its text.
- `prompt.txt`: exact translation instructions.
- `metadata.json`: selected model, source/prompt/translation hashes, status,
  actual usage, request time and token-based estimated cost.
- `review-checks.json`: a digit-sequence comparison and explicit human-review flags.

Digit checks normalize Urdu/Arabic decimal digits to Latin digits for comparison;
written-out numbers may produce a mismatch even in a correct translation. Matching
digits do not establish semantic accuracy. Check source/audio for missing turns,
numbers, units, negations, names, unclear passages and medical meaning.
Paragraphs are not verified speakers. No translation-side timing is invented.

Cost estimates use the selected model's listed standard text rates: USD0.40 per
million input tokens and USD1.60 per million output tokens, checked 17 October 2026.
They ignore cache discounts and are not an invoice or total transcription cost.
The [official model card](https://developers.openai.com/api/docs/models/gpt-4.1-mini)
currently marks this model deprecated; it is retained at the user's explicit
request for this experiment. Account availability must be verified in the live
test. An unavailable model reports an error rather than silently switching.
Request format follows the [Chat Completions reference](https://developers.openai.com/api/reference/resources/chat/subresources/completions/methods/create).

First review the two source/English pairs. Speaker alignment, editable UI, revision
approval and any production model migration are later separate milestones.
