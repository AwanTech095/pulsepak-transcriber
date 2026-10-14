# PulsePak local transcriber: working context

Updated: 2026-10-08. Branch: `feature/local-whisper`.

## Goal and decisions

- Build a separately deployable transcription service for a doctor's or clinic's GPU PC, alongside the API-backed application service.
- Start with Whisper, but compare measured quality and performance with other locally runnable models if Whisper is inadequate.
- Fine-tuning or training Whisper, including work aimed at translation, is an option after a reviewed baseline and suitable consented, labelled data exist. GPU lab access enables experiments; it does not itself establish that training will help.
- Keep the model's draft separate from doctor corrections. Clinical speech, medicine names, numbers, negation, and translation meaning need human review.

## Repository and current implementation

- This checkout tracks only `feature/local-whisper`; it was cloned with `--single-branch` from `https://github.com/AwanTech095/pulsepak-transcriber`.
- `README_LOCAL_WHISPER.md` and `docs/local-gpu.md` describe the existing GPU pilot.
- `backend/whisper_service/` is the independent authenticated, single-request-at-a-time transcription service; `backend/benchmark_whisper.py` is the local benchmark. The combined Whisper large-v3 + Qwen translation path currently exists in notebooks, not in the HTTP service.
- The API-backed doctor app on `main` remains a separate development path. This branch contains its baseline files but local-provider integration is unfinished.

## GPU PC observations (2026-10-08)

- Windows build 22621 (system product name reports Windows 10 Pro; Python reports Windows 11), Python 3.12, NVIDIA RTX A4000 with 16,376 MiB VRAM, about 15,840 MiB free at first check, 32 GB system RAM, about 397 GB free on D:.
- NVIDIA driver 596.71 reports maximum supported CUDA 13.2; installed CUDA Toolkit is 12.6.
- CUDA 12.6 cuBLAS is installed. cuDNN 9.4 for CUDA 12.6 is installed at `C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6`, but that directory was not on PATH at first check.
- No permitted representative recording was present in `recordings/` at first check. `recordings/synthetic_en.wav` is a generated 6.113-second English smoke-test clip. It cannot measure Urdu/Punjabi clinical accuracy.

## Completed GPU setup and first benchmarks (2026-10-08)

- Created ignored `.venv-gpu` and installed `backend/requirements-gpu.txt`: faster-whisper 1.2.1, CTranslate2 4.8.2, PyAV 18.1.0. The PC's global pip configuration adds `https://pypi.ngc.nvidia.com`, which currently fails DNS; overriding `PIP_EXTRA_INDEX_URL` to PyPI for the install allowed it to complete.
- For each GPU process, prepend `C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6` to `PATH`. CTranslate2 then reported one CUDA device and supported `float16`. Set `HF_HOME` to `D:\pulsepak-transcriber_v2\models\hf` to keep downloaded weights in the ignored workspace model folder.
- A direct Whisper tiny smoke test on the synthetic clip succeeded on CUDA `float16`, returning the generated English sentence. Model load was 8.184 s and inference was 1.375 s. Tiny was used only to verify inference, not to judge model quality.
- `large-v3-turbo` benchmark: run totals 40.780 s, 0.303 s, 0.271 s. First run included weight download/model load (reported model load 40.079 s); warm inference was 0.280 s on run 2. Sampled device-wide GPU 0 peak was 2,661 MiB. Evidence: `outputs/whisper-benchmarks/75e6bd5c8ea3491685b6cdcd71f21650/`.
- `large-v3` benchmark on the same clip: run totals 98.463 s, 0.522 s, 0.530 s. First run included weight download/model load (reported model load 97.535 s); warm inference was 0.513 s on run 2. Sampled device-wide GPU 0 peak was 4,613 MiB on the first run and 4,421 MiB on warm runs. Evidence: `outputs/whisper-benchmarks/3f997a68758044f6bee05fdac39db321/`.
- Both models returned the exact generated English sentence. These measurements are a GPU setup and short synthetic-clip result only. They do not establish Urdu/Punjabi accuracy, long-audio throughput, translation quality, or multi-user service behavior. Sampled VRAM is device-wide and may miss short peaks.

Repeat a benchmark in a new PowerShell terminal from the repository root:

```powershell
$env:PATH = 'C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6;' + $env:PATH
$env:HF_HOME = 'D:\pulsepak-transcriber_v2\models\hf'
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py recordings\synthetic_en.wav --model large-v3-turbo --language en --runs 3
```

## Current work and next checks

1. Have a fluent reviewer listen to `recordings/Consultation rec1.m4a` and prepare a reference transcript in the desired script. Review the candidate files in `outputs/consultation-rec1-review/` against the audio, especially medicine names, numbers, negation, omissions and translation meaning. The source language(s) and preferred output script are awaiting user confirmation.
2. Score turbo and large-v3 against that reference, then test focused settings or another model if the observed errors warrant it. Do not choose a winner from speed or script alone.
3. Exercise the standalone HTTP service on repeated requests and restart, then connect the chosen local route to the doctor app and package startup/recovery for a doctor PC.

## Real recording baseline (2026-10-09)

- User added `recordings/Consultation rec1.m4a`: 445.48 seconds, 7,215,635 bytes, AAC stereo 48 kHz. It and all generated results are ignored by Git. No reference transcript was present at the time of benchmarking.
- Same audio, automatic language detection, three runs each:

| Model | Detected language and script | Total run times | Sampled GPU 0 peak | Evidence folder |
| --- | --- | --- | --- | --- |
| large-v3-turbo | `en`, Latin script | 37.254 s, 15.584 s, 17.307 s | 2,832 MiB | `outputs/whisper-benchmarks/1b3a1fbd1d3c418997ccd72b2aa68a3e/` |
| large-v3 | `pa`, Gurmukhi script | 119.733 s, 67.046 s, 84.016 s | 5,834 MiB | `outputs/whisper-benchmarks/4469d4c4fd0e40eda79a3d58401915ae/` |

- The first auto run of each model included loading weights already cached on disk: 15.490 s for turbo and 23.951 s for large-v3. Subsequent runs kept the model loaded. Output lengths and segmentation varied substantially across repeated runs, especially large-v3; this needs review against the audio, not an assumption of accuracy.
- One Urdu-hint transcription run per model: turbo 21.546 s, 2,743 MiB sampled peak, mostly Arabic/Urdu script with some English, evidence `outputs/whisper-benchmarks/bb1fc5cba6ab455eb922fa20e24a340a/`; large-v3 58.914 s, 4,945 MiB sampled peak, mostly Arabic/Urdu script, evidence `outputs/whisper-benchmarks/458d29a4592e4db0966e3e5ff513e848/`.
- One large-v3 Urdu-hint direct English translation comparison completed in 87.339 s total for transcription plus translation. The translation pass reported 27.617 s; evidence `outputs/whisper-benchmarks/669d7d6a69b740219db2abc7265ff11c/`. Translation meaning has not been human-validated.
- Human-readable candidates were gathered into `outputs/consultation-rec1-review/` with its own README. Sampled VRAM is device-wide and approximate. No WER/CER, clinical accuracy, or translation-quality claim can be made without a reference and listener review.

## Conversation checkpoint

- User requested branch checkout and research; cloned only `feature/local-whisper`, read the branch README and setup guide, and inspected the service, app and hardware.
- User confirmed Whisper is the starting point, allows comparison with other GPU-compatible models, and wants the possibility of Whisper training/fine-tuning considered if results fall short.
- User requested this file be updated after each prompt or completed work so future sessions retain context. Add a dated entry for each substantive exchange and update the status above.
- On 2026-10-08, user asked to get cuDNN/GPU inference working and produce the first benchmark. Completed isolated setup, CUDA smoke test and three-run synthetic English benchmarks for turbo and large-v3. Asked for a permitted reviewed recording; none had been supplied when this entry was written.
- On 2026-10-09, user asked for the next step. Checked `recordings/`: only the ignored synthetic English smoke clip is present; no permitted Urdu/Punjabi/mixed speech or human reference transcript has been added. The next milestone is a reviewed real-speech baseline on identical clips for turbo and large-v3, followed by a decision on translation, another model, or fine-tuning based on observed errors. Service endurance and packaging can proceed separately while clips are prepared.
- On 2026-10-09, user added a 7-minute recording and asked us to proceed. Benchmarked turbo and large-v3 on the same 445.48-second file with automatic detection, then with an Urdu hint, and ran large-v3 direct English translation. Saved raw evidence and a review package. Asked for source language(s) and any human transcript; no answer or reference was available when this entry was written.
- On 2026-10-09, user asked how to test both Whisper models personally on this GPU PC in VS Code. Open `D:\pulsepak-transcriber_v2`, select a PowerShell terminal, and run the tested commands below. The environment and weights already exist on this PC; the commands set cuDNN and Hugging Face cache paths for that terminal only. Use the same recording and language hint for a fair speed comparison.

```powershell
cd D:\pulsepak-transcriber_v2
$env:PATH = 'C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6;' + $env:PATH
$env:HF_HOME = 'D:\pulsepak-transcriber_v2\models\hf'
nvidia-smi
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\Consultation rec1.m4a' --model large-v3-turbo --language ur --runs 1
.\.venv-gpu\Scripts\python.exe backend\benchmark_whisper.py 'recordings\Consultation rec1.m4a' --model large-v3 --language ur --runs 1
```

Each run prints its own folder under `outputs/whisper-benchmarks/` containing `run-1.txt` and `run-1.json`. The `--language ur` hint favors Arabic/Urdu script for this recording; `--language auto` gives a language-detection comparison but previously produced English for turbo and Gurmukhi Punjabi for large-v3. The first run in a process includes model loading, so repeat with `--runs 3` for warm-run timing.

- On 2026-10-09, user asked whether an English transcript is available. Yes: `outputs/consultation-rec1-review/large_v3_english.txt` contains the large-v3 direct audio-to-English translation draft from the 7-minute recording. `turbo_auto_run2.txt` is a separate Latin-script automatic-transcription draft; it should not be mistaken for the validated English translation. Both require listening review, and no human reference transcript was supplied yet.
- On 2026-10-09, user asked how GPU execution and hosting differ. Benchmarks invoke `WhisperEngine` directly in a local Python process; faster-whisper/CTranslate2 places model computation on the RTX A4000 (`device=cuda`, `compute_type=float16`), reads weights from the local Hugging Face cache, and exits after the run. No HTTP service is running merely because benchmarks were run; port 8002 was checked and had no listener at this checkpoint. `backend/run_whisper_service.py` can launch a token-protected FastAPI/Uvicorn service on `127.0.0.1:8002`, one worker, lazy model load and one inference request at a time. It currently returns transcription and segments, not the combined English translation. For a doctor with a suitable GPU PC, that PC can host the local service and the app backend can call localhost; reliable deployment still needs provider integration, automatic startup/restart and monitoring. For a separate GPU server, remote access needs an approved VPN or authenticated HTTPS reverse proxy plus uptime, networking and data-handling decisions. AnyDesk is for administration only, not an application API route.
- On 2026-10-09, user clarified the preferred initial architecture: use this 24/7 GPU lab PC as a shared model host, so CPU-only doctor PCs can send recordings through the application's backend to its API. Verified the existing service end to end over local HTTP with a temporary token: `/health` returned 200, a synthetic audio request returned 200, and the 445.48-second consultation request returned 200 in 13.788 seconds end to end with the model warm (13.199 seconds transcription). The temporary server and test token were stopped; port 8002 has no listener now. Added `docs/gpu-host-pilot.md` and linked it from `README_LOCAL_WHISPER.md`. Asked where the app backend will run relative to this PC; the answer is pending. Remote reachability, persistent startup, backend adapter and English translation are still to build.
- On 2026-10-09, user asked what to explore next. Recommendation: (1) create a human-checked original-script and English reference for `Consultation rec1.m4a` plus a few varied clips, scoring omissions, medicine names, numbers, negation and translation meaning; (2) build one end-to-end pilot with the app backend and Whisper API as separate processes on this GPU PC, keeping the model token server-side, adding bounded job queueing and review status; (3) verify restart/overnight operation and then choose private remote access. Do not select a model or begin fine-tuning solely from speed or one unreviewed recording. The current recommendation assumes hosting the application backend on the same GPU PC for the first pilot; revise after the user confirms its location.

## Conversation and research checkpoint (2026-10-14)

- User asked to recover context before choosing next work. Read this file, the branch and pilot docs, review package, Git state, and latest local output metadata. Branch remains `feature/local-whisper`. At that point the working tree was uncommitted and `backend/run_whisper_service.py` had been replaced by Seamless benchmark code, so its documented Whisper launch command would not have started the HTTP service. The launcher was restored from the committed version before publishing this work; the separate `backend/benchmark_seamless.py` was retained. No listener was found on port 8002 at the context check. `backend/benchmark_seamless.py`, the `--multilingual` faster-whisper experiment, and two ignored Seamless English-output JSONs dated 2026-10-13 are also newer than the earlier notes. Those Seamless outputs have no documented human quality review.
- User asked what Seamless is. Explained that Meta's SeamlessM4T v2 Large handles multilingual ASR and speech/text translation and is a comparison experiment here, not a selected PulsePak service model. The two saved English outputs do not establish consultation quality.
- User asked for research and a teammate workflow for code switching and speaker diarization on both the API-backed and local Whisper routes, before deciding reference-review and backend-hosting details. Added [the research and test plan](docs/code-switching-diarization.md). Research found that code switching and speaker attribution are separate tasks; original transcript, timed anonymous speaker spans, English translation, and doctor corrections should remain separate. Current OpenAI guidance recommends `gpt-transcribe` with expected-language and keyword context for original-language transcription. The repository's mocked `gpt-4o-transcribe` adapter is therefore a migration candidate. `gpt-4o-transcribe-diarize` can provide timed speaker segments for an interim comparison, but is scheduled for API removal on 2027-02-26; a durable speaker route still needs selection. Local faster-whisper has an uncommitted `multilingual=True` benchmark flag but no speaker labels; pyannote Community-1 is the local diarization candidate. These are research recommendations, not user-confirmed product decisions or validated accuracy results. Human-labelled code-switched and speaker-turn references are still required. No live API or pyannote tests were run in this exchange.
- User clarified that the teammate needs an executable handoff, not a conceptual plan. Added [the step-by-step testing README](README_TEST_CODE_SWITCHING.md), [blank review CSV](docs/code-switch-review-template.csv), and `backend/test_api_speech_candidate.py` for one explicitly invoked paid API request at a time. The README gives exact lab-PC Whisper commands, an API comparison, and three Colab cells for local pyannote diarization, plus what to review and return. Verified the helper compiles, `--help` works, and `httpx` encodes repeated language fields locally. No paid request, Colab model run, or new audio processing was performed. The user has not yet selected a production pipeline or confirmed cloud-processing permission for consultation audio.
- User asked to push the work to `feature/local-whisper`. During pre-push review, restored `backend/run_whisper_service.py` from the existing committed launcher because an unrelated Seamless experiment had overwritten that entry point. Kept the separate Seamless benchmark and the new test/research files. `how_to_run_codex.txt` is a machine-specific local note and was excluded from the commit. The launcher `--help` worked, changed Python files compiled, and the new Whisper `--multilingual` option completed a GPU smoke run on `recordings/synthetic_en.wav` in 6.975 seconds, returning the synthetic reference sentence. This is plumbing evidence only, not a code-switching quality result. Full pytest was unavailable in the current Python environments (`No module named pytest`). No paid API, Colab, or pyannote test was run. Commit `8915fe7` was pushed to `origin/feature/local-whisper` after a fetch confirmed no remote divergence.
