# Punjabi recognition drift investigation

## Filename-parity backend retest accepted

User reports run 20261018T134653Z-3bb0e339 works correctly. Verified original
upload_filename, reference prompt, completed source/English stages and matching
raw responses, exported files and SQLite job. Processing took 10.844 seconds.
Text inspection confirms the disputed Punjabi forms/details spelling and Muridke
are present; English preserves age/admission and stay-at-home meaning. Saved
filename-parity-verification.json. Keep this working configuration; a single
successful retest does not prove the filename was the causal factor.

## Standalone control and filename-parity revision

User completed the standalone control: run 20261018T134140Z-9efe5f5b correctly
preserves the disputed Punjabi your-forms and details spelling. Prompt hash and
input token counts match backend runs. Other wording still differs (for example,
doctor name spelling), so this is confirmation of the targeted Punjabi forms,
not proof of globally perfect transcription or a proven backend cause.

Known multipart difference was original filename versus UUID storage filename.
Backend now passes the sanitized original job filename into transcribe_once;
disk storage remains UUID-based. Metadata separates input_filename (stored path)
and upload_filename (actual multipart name). New offline test compares actual
multipart parts for original-file standalone versus UUID-file backend, including
filename, MIME and bytes: identical. 29 relevant checks passed. No prompt,
language or temperature change, source rewriting or paid call made by agent.

Restart the backend before a new live backend recording test so it imports this
code change. This removes a known difference for a controlled retest; it does
NOT establish that filename affects ASR or explain provider internal decoding.

18 October 2026. User identified the accepted reference's Punjabi your-form
being rendered as a different word in later backend outputs. This is a source
quality issue, not just English phrasing or display order.

## Established evidence

- Successful reference is outputs/openai-transcribe/20261016T213504Z-1100f7ad.
- Latest backend sample is outputs/backend-openai/20261018T132915Z-41925519.
- Exact source prompt matches reference hash dee2ad8b... . The earlier wrong
  0dda387c... integration is a separate, corrected mistake.
- Original current WAV and stored backend WAV hashes match; both have 10,882,638
  bytes. Original historical metadata did not save an audio SHA, so historical
  identity is based on the user-confirmed sample/reference and filename/size.
- Input token counts match reference (399 text, 566 audio), model label is the
  same and both record automatic language detection.
- The wrong word is already in raw-response text from OpenAI, byte-for-byte
  preserved in result.original_text. Backend does not translate or normalize
  source text; English translation happens afterward.
- Current standalone and backend share transcribe_once. Offline multipart
  comparison confirms identical model, prompt, format, file content/MIME and
  filename when invoked on the same path; source text remains unchanged even
  when the provider fixture contains the disputed form.
- Earlier backend upload filenames were UUIDs; standalone filename was the
  original recording name. Latest revision preserves the original on upload.
  No evidence yet establishes this as the cause.

## What is not established

No exact internal provider decoding cause or historical model snapshot can be
inferred from these artifacts. Historical full HTTP request settings were not
saved. Calling this deliberate translation into Urdu is not established either.
Most plausible working explanation is inconsistent ASR recognition/orthography
for this Punjabi phrase, not application replacement. This remains an inference.

Neither current path explicitly sets ASR temperature. Do not promise that zero
temperature fixes it: the official transcription API says zero can trigger
adaptive temperature increases:
https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create
Do not invent a dated model snapshot: the selected model's official page does
not establish a historical version for the successful request:
https://developers.openai.com/api/docs/models/gpt-4o-transcribe

## Bounded next control

One ASR-only repeat through the standalone script, on the original recording and
unchanged user-approved prompt. Script now uses backend/.env when no environment
key is supplied; no repeated key entry. No English translation request needed.

```powershell
.\backend\.venv\Scripts\python.exe backend/check_openai_transcription.py --audio "C:\Users\User\Downloads\dummy-rec1_wqgtgom3.wav" --prompt-file backend/prompts/urdu_punjabi_transcription.txt
```

This is one paid request when the user runs it. Result may help isolate current
standalone behavior but one success/failure does not prove a universal cause.
Do not rewrite raw Punjabi, auto-replace words or change prompts during the control.
Future source metadata records safe request fields (not credentials or prompt
body) to improve reproducibility auditing. No paid call was made in this audit.
