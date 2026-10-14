# Code switching and speaker diarization: research and test plan

Updated: 2026-10-14. Research plan, not a validated model selection or deployed feature.

## The two problems

- **Code switching**: one person moves between Urdu, Pakistani Punjabi, and English, sometimes inside one sentence. A recognizer can lock onto one language, transliterate a word, translate it, or omit it. A recording-wide language label cannot describe every phrase. Different scripts also make plain word error rate (WER) misleading unless the output policy is fixed first. See [PolyWER](https://aclanthology.org/2024.findings-emnlp.356.pdf).
- **Speaker diarization**: determine *who spoke when*. Anonymous `speaker_1` and `speaker_2` are acoustic clusters, not proof that either is the doctor or patient. Overlap, short turns, similar voices, noise, and microphone position can confuse assignment. Diarization does not transcribe or translate speech.
- A language change does not imply a speaker change. A speaker change does not imply a language change. Keep both as independent annotations.

## Current options and their limits

| Route | Starting test | What it yields | Limitation to test |
| --- | --- | --- | --- |
| API transcription | OpenAI `gpt-transcribe`, with expected `languages`, relevant `keywords`, and a short context `prompt` | Original-language text; detected language list | No documented diarized segments in this response; the model must be tested on our Urdu/Punjabi/English clips and script policy. Existing `gpt-4o-transcribe` adapter has only mocked tests. |
| API diarization pilot | `gpt-4o-transcribe-diarize`, `response_format=diarized_json`, `chunking_strategy=auto` for recordings over 30 seconds | Timed text segments with anonymous speaker labels; optional reference voice clips | No prompt support. This model is scheduled for API removal on 2027-02-26; it is a short-lived comparator, not a durable dependency. Do not assume its wording matches the main transcription pass. |
| Local Whisper transcription | Existing faster-whisper `large-v3` and `large-v3-turbo`, compare `language=auto`, `language=ur`, and `language=auto` plus `multilingual=True` | Original text and approximate segment times | `multilingual=True` detects language per decoding segment, not per word; global `source_language` remains a summary. It does not produce speaker labels. Forced `ur` can improve script consistency while losing English/Punjabi words. |
| Local diarization pilot | `pyannote/speaker-diarization-community-1` on the same audio; optionally test WhisperX for word alignment | Speaker time spans; `exclusive_speaker_diarization` helps assign one speaker to transcript spans | Requires separate setup and Hugging Face model access; overlap and word alignment remain imperfect. Test on the RTX A4000 before sizing deployment. |

OpenAI currently recommends `gpt-transcribe` for file transcription. Its `languages` field accepts a list of expected input languages; verify whether the API accepts `pa` for the current model rather than silently substituting a different code. The API guide still documents `gpt-4o-transcribe-diarize` for labels, while its deprecation page gives the 2027 removal date. This leaves a product migration issue to resolve before relying on that model long term. Sources: [OpenAI transcription overview](https://developers.openai.com/api/docs/guides/transcription), [file transcription guide](https://developers.openai.com/api/docs/guides/speech-to-text), [deprecations](https://developers.openai.com/api/docs/deprecations).

faster-whisper documents `multilingual=True` as language detection on every segment. This may help turns that switch language; it cannot guarantee correct words at a switch within a segment. Use the existing flag only as an A/B test. Sources: [faster-whisper implementation](https://github.com/SYSTRAN/faster-whisper/blob/master/faster_whisper/transcribe.py), [project discussion](https://github.com/SYSTRAN/faster-whisper/discussions/1026).

For local diarization, pyannote Community-1 can run locally, accepts an optional known speaker count, and exposes both ordinary and exclusive diarization. WhisperX combines Whisper, alignment, and diarization, but its own documentation warns that overlapping speech and diarization are imperfect and that language-specific alignment models are needed. Sources: [pyannote model card](https://huggingface.co/pyannote/speaker-diarization-community-1), [WhisperX README](https://github.com/m-bain/whisperX).

## Shared result contract to design around

Store the original audio, raw provider output, model/version/settings, and a separate editable review result. A draft segment can contain `start`, `end`, `text`, `speaker_id` (nullable), `language` (nullable), and `overlap_or_uncertain` (boolean). Translation has its own text and review state. Do not fabricate word times, a language per word, or a doctor/patient role from an anonymous speaker ID. Let the reviewer assign roles and fix speaker boundaries. Where text and diarization disagree at a boundary, leave the span unresolved for review instead of forcing a label.

Suggested flow:

```text
permitted audio -> preserve original -> normalize working copy
                -> ASR original-language draft -> timed text spans
                -> diarization on the same audio -> speaker spans
                -> conservative time alignment -> review screen
                -> human correction/role confirmation -> English translation draft -> human approval
```

The API route can test the diarizing API response alongside `gpt-transcribe` this week, but should keep these provider adapters separate. The local route can pair faster-whisper output with pyannote spans. Translate *after* retaining the original, preferably per reviewed utterance or turn with context, so the English rendering cannot overwrite source words or speaker attribution. These are design recommendations to validate, not claims of achieved accuracy.

## One teammate's reproducible test workflow

1. **Build a small permitted test set.** Start with 10–20 clips of 15–60 seconds from multiple speakers and microphones, then two full consultations. Include Urdu only, Punjabi only, English only, between-turn switches, within-sentence switches, English medical words inside Urdu/Punjabi, quiet speech, interruptions, and overlapping doctor/patient speech. Do not upload consultation audio to Colab or an API unless the team has permission for that destination. Synthetic/public speech is suitable for a plumbing test, not for clinical accuracy claims.
2. **Make a reference before choosing a winner.** A fluent reviewer listens to each clip and records verbatim original-language words in an agreed script, times of speaker changes, anonymous speaker IDs, overlap, switch spans, and critical items (medicines, dose, numbers, symptoms, negation). A second reviewer resolves uncertain spans. Keep an English reference separately. Mark unintelligible speech rather than guessing.
3. **Run local Whisper on the same files.** On the lab PC, set the cuDNN `PATH` and `HF_HOME` as in `README_CHAT.md`, then run the existing benchmark on each clip with identical model and audio:

   ```powershell
   .\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\Consultation rec1.m4a' --model large-v3 --language auto --runs 1
   .\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\Consultation rec1.m4a' --model large-v3 --language ur --runs 1
   .\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\Consultation rec1.m4a' --model large-v3 --language auto --multilingual --runs 1
   ```

   Repeat for turbo and for short labelled clips. `--multilingual` is present in the current uncommitted benchmark code. Record output folder, settings, run time, GPU memory, and failure cases. These commands test transcription and segment times only.
4. **Run API candidates on the same clips.** In a private team test environment, send each permitted file from the backend, not the browser, to `gpt-transcribe` with relevant expected languages and minimal genuine medical keywords; save the raw response. In a separate request, test `gpt-4o-transcribe-diarize` with `diarized_json` and automatic chunking; save raw timed speaker segments. Do not treat the second result as a rewrite of the first. Log rejected language codes or unsupported options, costs, latency, and model IDs. No live API call has yet been made in this repository.
5. **Test local diarization separately.** In a fresh Colab GPU runtime *or* isolated lab-PC environment, install the current `pyannote.audio` package, accept the Community-1 model conditions, load it with a personal Hugging Face token, move the pipeline to CUDA if available, then process exactly the same permitted clips. For known two-person clips compare default speaker detection with `num_speakers=2`. Export regular and exclusive speaker spans as JSON with the same audio time base. Keep tokens out of notebook files and Git. Do not assume Colab and the A4000 have equal timing or memory.
6. **Score the independent tasks.** Report omissions/substitutions by language and near switch points; critical-term error count; script or unwanted translation errors; speaker count and turn-attribution errors; overlap misses; and overall latency. WER/CER can supplement listening review once script normalization is fixed. For diarization use speaker-confusion/missed-speech/false-alarm counts or diarization error rate with a stated overlap policy. Assess English translation against the audio, not merely against the ASR text. Save audio IDs rather than patient names in the comparison sheet.
7. **Choose a pilot configuration from evidence.** Compare each route with the same review references. Pick a transcription setting and a diarization path independently. Keep a manual `unknown speaker` fallback and doctor review even if the measured scores improve. Use the results to decide whether short-window reprocessing, prompts/keywords, pyannote, another model, or later fine-tuning is worth implementing.

## Questions still requiring product decisions

- Desired original script for Punjabi: Shahmukhi, Gurmukhi, Roman, or the script spoken-language reviewers find most usable? Script policy changes evaluation and correction UI.
- Does the doctor need anonymous `Speaker 1/2`, confirmed `Doctor/Patient`, or both? How should overlapping speech be displayed?
- Is cloud processing of real consultations approved for the intended API provider and Colab test environment?
- What amount of speaker/timing detail is required in the doctor's final report? The review UI can keep optional fields until that is settled.
