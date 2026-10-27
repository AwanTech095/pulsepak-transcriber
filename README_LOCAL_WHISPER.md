# PulsePak local Whisper service: branch context

Updated: 8 October 2026. Branch: **`feature/local-whisper`**.

Read this first when opening the project on the GPU lab PC or handing the work
to another developer or coding assistant. Follow [the GPU setup tutorial](docs/local-gpu.md)
for installation and exact commands.

## Purpose and agreed scope

PulsePak transcribes Urdu, Pakistani Punjabi, English, and mixed doctor-patient
consultations. We are developing two processing services in parallel:

| Development path | Branch | Role |
| --- | --- | --- |
| API-backed application | `main` | Existing React doctor workspace and FastAPI/Gemini processing |
| Local-model service | `feature/local-whisper` | Test and package an independent GPU-based transcriber for a doctor or clinic |

The intended second offering is a complete local GPU box with the model and
service installed. The university GPU PC is our development and evaluation
machine. It could also host a pilot if power, internet, permission, and uptime
are established; access to the lab does not establish 24/7 hosting.

This branch was created from the committed API baseline (`3cb7f69`). Existing
API/frontend files are therefore present, but the local-model work runs through
its own environment and launchers. The initial GPU pilot commit is `8550a19`.
Continue API development on `main` and local-model development on this branch.
Shared improvements must be merged or cherry-picked deliberately.

## What we already learned

- Whisper successfully ran in manual Colab experiments. Original transcription
  was useful on some samples, but direct English translation sometimes returned
  Romanized Punjabi or mixed output.
- Qwen3-4B was tested as a text-to-English fallback. It helped on one submitted
  transcript, but the longer Pasoori example still exposed meaning errors.
- The finalized combined notebook uses **Whisper large-v3**, default language
  hint `ur`, a direct English pass, a language check, and conditional Qwen
  translation of the original transcript. Models load sequentially.
- Short and longer Colab runs exercised both keep-Whisper and Qwen-fallback
  routes. This establishes routing behavior, not consultation accuracy.
- TransLynx and SeamlessM4T comparison notebooks remain historical experiments;
  neither was selected after the user's tests.
- Songs are stress tests. They do not establish doctor-conversation performance.

The lab PC has now become available, including instructor-proposed AnyDesk
access from home. Its actual GPU specifications, dependency compatibility,
local inference performance, and continuous availability are still unverified.

## Model choice: keep these experiments distinct

| Workflow | Model | Output |
| --- | --- | --- |
| First local benchmark and standalone service | `large-v3-turbo` by default; also compare `large-v3` | Original transcript with segments |
| Direct audio-to-English comparison | `large-v3` | Transcription plus separate English pass |
| Finalized combined notebook | `large-v3` + `Qwen/Qwen3-4B-Instruct-2507` | Original, Whisper English candidate, gate decisions, and selected translation |

Turbo is used for transcription here. Do not replace large-v3 with turbo in the
dual-pass translation notebook. The standalone HTTP service does **not** yet
run Qwen or return the combined notebook report. All model output needs review.
Neither forcing `ur` nor `pa` guarantees correct recognition or Shahmukhi script.

## Files prepared on this branch

| File | Purpose |
| --- | --- |
| [docs/local-gpu.md](docs/local-gpu.md) | Windows/Linux setup, CUDA prerequisites, benchmarks, notebook, service, and Git workflow |
| [notebooks/pipeline_colab.ipynb](notebooks/pipeline_colab.ipynb) | Preserved finalized manual Colab Whisper/Qwen pipeline |
| [notebooks/pipeline_local_gpu.ipynb](notebooks/pipeline_local_gpu.ipynb) | Same pipeline adapted to local audio paths and repository helpers |
| [notebooks/turbo_qwen_dummy_local.ipynb](notebooks/turbo_qwen_dummy_local.ipynb) | Batch `dummy_rec1`–`dummy_rec3`: turbo with `ur` hint, then Qwen text-to-English, two TXT files per recording |
| [backend/run_turbo_qwen_batch.py](backend/run_turbo_qwen_batch.py) | Preferred VS Code terminal batch: turbo `ur` transcript, Qwen Roman text, and Roman-aided English on the local GPU |
| [backend/build_local_pipeline_notebook.py](backend/build_local_pipeline_notebook.py) | Rebuild the local notebook from the finalized Colab artifact |
| [backend/benchmark_whisper.py](backend/benchmark_whisper.py) | Repeated cold/warm transcription tests, optional large-v3 translation, JSON/TXT evidence |
| [backend/run_whisper_service.py](backend/run_whisper_service.py) | Independent service launcher; localhost port 8002, one worker |
| [backend/check_whisper.py](backend/check_whisper.py) | Authenticated health/audio client with configurable request timeout |
| [backend/whisper_service/](backend/whisper_service/) | Existing bounded decoder, lazy model loading, authenticated HTTP service |
| [backend/requirements-gpu.txt](backend/requirements-gpu.txt) | Separate benchmark/service dependencies |
| [backend/requirements-gpu-notebook.txt](backend/requirements-gpu-notebook.txt) | Additional Qwen and Jupyter dependencies; CUDA PyTorch installed separately |
| [backend/tests/test_local_gpu.py](backend/tests/test_local_gpu.py) | Notebook syntax/portability and configured model reporting checks |
| [readmeUpdated.md](readmeUpdated.md) | Broader project history and API prototype progress |

Use `.venv-gpu` on the lab PC. Do not reuse or copy `backend/.venv` from the API
development machine. Recordings, model folders, environments, databases and
outputs are ignored by Git and must be transferred or downloaded separately.

## Current implementation status

**Prepared and checked locally:**

- Separate GPU dependencies, benchmark runner, and service launcher.
- Local adaptation of the finalized notebook without `google.colab` uploads or
  downloads; input paths are edited in cell 3 and results saved locally.
- Benchmark evidence includes model load/inference time, duration, sampled GPU 0
  memory, hardware, versions, original text and optional translation.
- The service retains its model across requests, requires a private token,
  limits uploads/duration, deletes temporary audio and rejects concurrent work.
- The health response reports the configured model accurately.
- All 69 backend tests passed after the GPU additions. The API frontend build
  passed before branching. These checks did not execute GPU model inference.

**Still to do on the lab PC:**

1. Record OS, GPU model, total/free VRAM, RAM and free disk space.
2. Install the isolated environment and compatible CUDA/cuDNN libraries.
3. Run turbo and large-v3 on the same permitted recordings.
4. Run the combined local notebook if memory and PyTorch/CTranslate2 support permit.
5. Review accuracy using human transcripts, then compare with the API baseline.
6. Test the independent endpoint and repeated warm requests.
7. Establish uptime and remote connectivity, then package persistent startup,
   restart recovery, monitoring and the doctor's installation workflow.

Authentication for a multi-user doctor portal, full app integration with this
local route, and a production deployment are not completed by this branch.

## First session on the GPU PC

Clone into a separate folder:

```powershell
git clone --branch feature/local-whisper https://github.com/AwanTech095/pulsepak-transcriber.git pulsepak-whisper
cd pulsepak-whisper
git branch --show-current
nvidia-smi
```

Then follow [docs/local-gpu.md](docs/local-gpu.md). Do not skip CUDA library
checks: working `nvidia-smi` alone does not prove model inference works.
The notebook additionally requires CUDA-enabled PyTorch in the same environment.

Once installed, the first benchmark is:

```powershell
.\.venv-gpu\Scripts\python.exe backend/benchmark_whisper.py recordings/sample.wav --model large-v3-turbo --language ur --runs 3
```

Copy your permitted recording to that path first. Outputs are written under
`outputs/whisper-benchmarks/`. The first run may download weights and load the
model; subsequent runs retain the loaded model. GPU memory sampling is approximate,
device-wide, and includes other processes. Respect the lab's shared GPU allocation.

## Hosting and AnyDesk

AnyDesk lets us operate the lab desktop; it is not the application's audio API
connection. The prepared Whisper service binds to `127.0.0.1:8002`, so test it
on that PC first. External access needs an approved VPN/tunnel or authenticated
HTTPS setup. Disconnecting AnyDesk normally leaves a process running, but terminal
closure, sign-out, sleep or reboot can stop it.

The lab GPU PC was verified as a possible initial API host on 9 October 2026:
an authenticated local HTTP request transcribed the 7-minute test recording on the
RTX A4000. See [the GPU host pilot plan](docs/gpu-host-pilot.md) for the intended
doctor-app-to-GPU-PC arrangement and the work required before remote access.
For code-switching and speaker-label evaluation, give a teammate the
[step-by-step test handoff](README_TEST_CODE_SWITCHING.md).

To process `recordings/dummy_rec1.mp4` through `dummy_rec3.mp4` directly on the
lab GPU PC from a **VS Code PowerShell terminal**, use the `.venv-gpu` Python:

```powershell
$env:PATH = 'C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6;' + $env:PATH
$env:HF_HOME = 'D:\pulsepak-transcriber_v2\models\hf'
.\.venv-gpu\Scripts\python.exe backend\run_turbo_qwen_batch.py
```

The command saves `dummy_rec1.urdu.txt`, `dummy_rec1.roman.txt`, and
`dummy_rec1.english-roman-aided.txt`, with the same set for rec2 and rec3, in
`outputs/dummy-turbo-qwen/`. Whisper turbo transcribes with an `ur` hint; Qwen
romanizes the text and translates using both script versions. Both models run
locally on the GPU and load sequentially. No JupyterLab install is needed. If
transcription files were saved but Qwen failed, rerun with `--translate-only` to
reuse them. The first Qwen run may download model weights.

To compare the Roman-script route against the earlier English drafts, run with
`--translate-only`. It preserves existing `.urdu.txt` and `.english.txt` files
and adds `dummy_rec1.roman.txt` and `dummy_rec1.english-roman-aided.txt` (plus
the matching files for rec2/rec3).
Qwen romanizes the saved Urdu-script transcript; it then translates using both
the original script and Roman version. Romanization does not re-listen to audio
or recover words that Whisper missed. Review both English variants against audio.

Confirm overnight/weekend power, internet, shared use, administrator permission,
and restart recovery independently. If continuous university hosting is unavailable,
the lab still serves its purpose for evaluating and packaging the clinic's own box.

## Fine-tuning is a later decision

No fine-tuning has been implemented or run. First establish a baseline and identify
recurring dialect or medical-term recognition errors. Training needs permitted
audio paired with accurate transcripts, varied speakers, and separate evaluation
speakers. Training GPU requirements differ from inference; assess full training
versus LoRA after identifying the hardware. Transcription improvements must not
be assumed to fix translation or speaker separation.

## Continue development safely

Before making changes, check your branch and working tree:

```powershell
git branch --show-current
git status
git pull --ff-only origin feature/local-whisper
```

Commit only intended source changes, then push to `feature/local-whisper`.
Pull before moving between PCs. Do not force-push to resolve divergent work.
Keep secrets and consultation audio out of commits. When changing the local
notebook, maintain its generator, rebuild it and review the generated diff.

For a coding assistant: read this file and `docs/local-gpu.md` first. Preserve
the separate API development path, distinguish actual GPU measurements from
mocked/static checks, and update this context as lab tests are completed.
