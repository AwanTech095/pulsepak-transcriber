# Teammate handoff: test mixed languages and speakers

**Goal:** Find out whether the transcriber keeps Urdu, Pakistani Punjabi, and English words when a person switches language, and whether it correctly marks doctor/patient turns. This is a **test**, not a model deployment. Allow about half a day for setup and first runs; human listening and marking takes longer.

**Start here:** Use **one 30–60 second mixed-language clip** to learn the process. Run Steps 1–4 on the lab GPU PC and send the first results. Then expand to more clips. Step 5 adds an API comparison if an approved OpenAI key and permission to send the audio are available. Step 6 tests local speaker labels in Colab. You can report useful results after Step 4 even if the optional services are unavailable.

## 1. Prepare clips and the answer sheet

1. Use **permitted** audio only. First make **one 30–60 second clip** containing a language switch and two speakers, if possible. Save it as `recordings/test_clips/clip_01.m4a`. Audacity or any audio editor can export the clip. Avoid cutting in the middle of a word. Keep an untouched copy of the source recording. The `recordings/` folder is ignored by Git. After the first walkthrough, expand to 10–20 clips of 15–60 seconds each.
2. Include at least one example of each: Urdu only; Punjabi only; English only; one speaker switching language mid-sentence; doctor and patient switching language between turns; an English medicine name inside Urdu/Punjabi; interruption or overlapping speech; background noise.
3. Copy [the review template](docs/code-switch-review-template.csv) into a private spreadsheet. **Listen before reading model output.** For each 5–15 second stretch, fill `clip_id`, `start_seconds`, `end_seconds`, `reference_speaker`, `reference_languages`, `reference_words`, and `critical_item`. For example, `reference_speaker` could be `A`, `reference_languages` could be `ur,en`, and `critical_item` could be `medicine name`. Leave candidate columns blank until Step 4. Write `[unclear]` when the audio is unclear. Use the same Punjabi script policy across all clips. Another fluent listener should resolve uncertain clinical words.
4. Keep the answer sheet private. Send the tester only files approved for the test destination. Do not put patient names, audio, API keys, or raw clinical transcripts in Git.

## 2. Open the lab-PC terminal

In VS Code, open `D:\pulsepak-transcriber_v2` and select a **PowerShell** terminal. Paste these lines:

```powershell
cd D:\pulsepak-transcriber_v2
$env:PATH = 'C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6;' + $env:PATH
$env:HF_HOME = 'D:\pulsepak-transcriber_v2\models\hf'
nvidia-smi
```

If `nvidia-smi` or `.\.venv-gpu\Scripts\python.exe` does not exist, record the exact error and stop; do not reinstall the GPU stack as part of this test.

## 3. Run the mixed-language Whisper comparison

Replace `clip_01.m4a` below with your first clip. Run all four commands against **the same audio**. The final line printed by each command is its unique results folder. Copy those four paths into the review sheet.

```powershell
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\test_clips\clip_01.m4a' --model large-v3 --language auto --runs 1
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\test_clips\clip_01.m4a' --model large-v3 --language ur --runs 1
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\test_clips\clip_01.m4a' --model large-v3 --language auto --multilingual --runs 1
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\test_clips\clip_01.m4a' --model large-v3-turbo --language auto --multilingual --runs 1
```

Repeat for the other clips. Each results folder contains `run-1.txt` (easy to read) and `run-1.json` (segments, settings, time, GPU memory). If another PC has an older clone without `--multilingual`, update it from `feature/local-whisper` first. Whisper results have timestamps but **no speaker IDs**. `language=ur` is a hint, not a command to translate. It may improve Urdu script while hurting English/Punjabi words. The four modes are candidates, not a ranking.

## 4. Listen and mark errors

For each clip, compare each `run-1.txt` with your answer sheet while listening again. In the sheet, mark:

- **Missing or changed words:** especially the 3–5 words before and after a language switch.
- **Wrong language or script:** English spoken but changed into Urdu/Punjabi, or Punjabi changed into another script or meaning.
- **Clinical errors:** medicine names, doses, numbers, symptoms, and negation such as “no pain.”
- **Timing:** segment starts/ends noticeably late or early.
- **Invented speech:** text appears during silence or contains words nobody said.

Write one row per error or uncertain span. Do **not** score only with one whole-recording percentage. Count errors near language switches separately from errors in single-language speech. Mark a model run as `needs_review` even when it looks fluent. At this point you can already report which settings helped and which failed.

## 5. Optional: compare the API route

Only use clips approved for OpenAI processing and an OpenAI project with billing enabled. The helper makes **one paid request per command**, saves the raw response locally, and does not retry automatically. It does not change the app backend. In the same PowerShell terminal, set `OPENAI_API_KEY` privately using your team’s normal secret procedure; do not paste the key into a notebook, command, screenshot, or Git file.

```powershell
.\.venv-gpu\Scripts\python.exe backend\test_api_speech_candidate.py 'recordings\test_clips\clip_01.m4a' --model gpt-transcribe
.\.venv-gpu\Scripts\python.exe backend\test_api_speech_candidate.py 'recordings\test_clips\clip_01.m4a' --model gpt-transcribe --languages ur pa en --keyword 'known medicine name'
.\.venv-gpu\Scripts\python.exe backend\test_api_speech_candidate.py 'recordings\test_clips\clip_01.m4a' --model gpt-4o-transcribe-diarize
```

The first two commands compare transcription **without and with context**. Replace the example keyword with a term genuinely relevant to that clip; omit `--keyword` if none is known. If the API rejects a language code such as `pa`, record the rejection, then run a **new, explicitly chosen** test without that code. The last command returns timed anonymous speaker segments. Do not assume it has the same wording as the first two. Results are saved under `outputs/api-speech-tests/`, which is ignored by Git. Record API latency and errors in the same review sheet. The older diarization API model is a temporary comparison because OpenAI lists a February 2027 removal date.

## 6. Optional: test local speaker labels in Google Colab

Use **only audio approved for Colab**. This is a separate run from Whisper; it answers who spoke when. A personal Hugging Face account must accept the conditions for [`pyannote/speaker-diarization-community-1`](https://huggingface.co/pyannote/speaker-diarization-community-1). In Colab select **Runtime → Change runtime type → GPU**, then execute these cells in order in a fresh notebook. If package installation asks for a runtime restart, restart and continue from Cell 2.

**Cell 1: install**

```python
!pip -q install "pyannote.audio>=4,<5"
```

**Cell 2: upload one approved short clip and load the model**

```python
from google.colab import files
from getpass import getpass
from pyannote.audio import Pipeline
import torch

uploaded = files.upload()  # choose one test clip
audio_path = next(iter(uploaded))
hf_token = getpass("Hugging Face read token: ")
pipeline = Pipeline.from_pretrained(
    "pyannote/speaker-diarization-community-1", token=hf_token
)
if torch.cuda.is_available():
    pipeline.to(torch.device("cuda"))
print("Audio:", audio_path, "GPU:", torch.cuda.is_available())
```

**Cell 3: produce anonymous speaker spans**

```python
import json

result = pipeline(audio_path)  # use num_speakers=2 only if exactly two are audible
def spans(annotation):
    return [
        {"start": round(turn.start, 2), "end": round(turn.end, 2), "speaker": speaker}
        for turn, _, speaker in annotation.itertracks(yield_label=True)
    ]

speaker_result = {
    "audio": audio_path,
    "regular": spans(result.speaker_diarization),
    "exclusive": spans(result.exclusive_speaker_diarization),
}
with open("speaker_spans.json", "w", encoding="utf-8") as output:
    json.dump(speaker_result, output, ensure_ascii=False, indent=2)
files.download("speaker_spans.json")
print(*speaker_result["regular"], sep="\n")
```

Compare `speaker_spans.json` with the **audio** and your reference speaker turns. Count missed turns, swapped speakers, false extra speakers, and overlapping speech. The model labels `SPEAKER_00` etc.; a human must decide who is doctor or patient. Run the same clip twice only if testing an explicit change such as `pipeline(audio_path, num_speakers=2)`.

## 7. Send the result package to the project lead

Send: the private reference sheet; clip IDs and durations; each Whisper results folder name; API `response.json` folder names if used; `speaker_spans.json` if used; and a short summary of the three worst code-switch and speaker errors. Use your approved private transfer channel for any audio/transcript. State which steps were skipped and why. **Do not select a production model from one clip.** The lead can then decide whether to add pyannote to the GPU service, use a temporary API diarization route, change transcription context, or collect more references.

Background and source links: [research plan](docs/code-switching-diarization.md), [OpenAI transcription guide](https://developers.openai.com/api/docs/guides/transcription), [pyannote model card](https://huggingface.co/pyannote/speaker-diarization-community-1).
