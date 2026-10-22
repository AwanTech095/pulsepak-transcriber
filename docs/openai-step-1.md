# Step 1 only: one OpenAI diarization test

For the later, separate `gpt-4o-transcribe` script-control experiment, see
[prompted transcription comparison](openai-prompted-test.md).

The working app is restored to the committed Gemini baseline. This script does
not change the app, database, frontend, translation or role labeling. It sends one
recording to `gpt-4o-transcribe-diarize` and saves the actual response for review.

Branches: `feature/api-openai` for this backend experiment;
`feature/transcriber-review-ui` starts from the same stable `main` baseline for
the partner's future frontend work. The earlier broad experiment is preserved in
a named Git stash, not applied to either branch. Context documents remain available.

From `pulsepak-transcriber/`, check the file first without using a key:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_openai_diarization.py --audio "..\doctor_patient_convo.mp4" --dry-run
```

For the first paid test, preferably choose a permitted 30–60-second recording with
two known speakers. The example MP4 is an existing recording, not a verified short
test or an assertion of recording permission. Replace the path with your chosen clip.

```powershell
.\backend\.venv\Scripts\python.exe backend/check_openai_diarization.py --audio "C:\path\to\short-consultation.wav"
```

Enter the API key at the hidden prompt in your terminal. It is not printed or saved.
If `OPENAI_API_KEY` is already set, the script uses it. No key needs to be sent in
chat. This uses the existing environment's `httpx`; if it is missing, install
`backend/requirements-app.txt` into that environment first.

The script makes exactly one request, with no automatic retries. It saves these
files under `outputs/openai-smoke/<run-id>/`, which Git ignores:

- `raw-response.json`: original successful JSON response.
- `transcript.txt`: returned transcript.
- `speaker-segments.json`: returned speaker IDs, text and timing fields.
- `metadata.json`: model, input-language hint, file size, request time, request ID and usage where supplied.

For inputs over 30 seconds the diarization API requires chunking; the script always
uses `auto`. It deliberately omits prompt and timestamp-granularity options, which
the diarization model does not support. It uses automatic language detection unless
you supply `--language`. Request format follows the
[official API reference](https://developers.openai.com/api/reference/resources/audio/subresources/transcriptions/methods/create).

To compare an Urdu input-language hint with the existing automatic-detection run,
repeat your previous command with `--language ur` appended:

```powershell
.\backend\.venv\Scripts\python.exe backend/check_openai_diarization.py --audio "C:\path\to\short-consultation.wav" --language ur
```

Replace the example audio path with the same actual file used previously. Each run
saves a new output directory, preserving earlier results. `language_hint` in the
metadata is `"ur"` for this experiment or `null` for automatic detection. This hint
describes input language; it does not guarantee Urdu/Shahmukhi script or translate
Punjabi into Urdu. Compare script consistency, Punjabi/English wording and speaker
assignments against the audio before deciding which setting to keep.

After the run, review only these questions before integrating anything:

1. Did this account access the selected model successfully?
2. Did the transcript preserve Urdu/Punjabi/English switches and important words?
3. Did the same person keep the same speaker ID, even when switching language?
4. Did it merge speakers, invent speakers or miss turns? Do times match playback?
5. How long did the request take, and what usage did it report?

Speaker IDs are anonymous labels, not automatically confirmed doctor/patient roles.
No translation, role inference or UI change is part of this test. Review the actual
result together before taking the next implementation step.
