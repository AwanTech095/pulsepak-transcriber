# Resume the local GPU transcription work

Checkpoint: 2026-10-27, branch `feature/local-whisper` of
`https://github.com/AwanTech095/pulsepak-transcriber`.

## Start a new chat

Tell the new assistant: "Read `README_RESUME_LOCAL_GPU.md` and `README_CHAT.md`
first, then inspect the linked guides and current code. We are continuing the
PulsePak transcription R&D on `feature/local-whisper`. The separately saved
`data/local-handoff-2026-10-27/` archive contains the recordings and outputs;
restore those folders before rerunning experiments. Summarize what is complete,
what remains unvalidated, and the next decision before making changes."

`README_CHAT.md` is a chronological summary of the important prompts, results,
decisions and open questions. It is not a verbatim export of the chat. If exact
wording matters, save a separate conversation export as well.

## Restore the project

Clone or update this branch, then read [the conversation record](README_CHAT.md),
[the local Whisper overview](README_LOCAL_WHISPER.md), and
[the GPU setup guide](docs/local-gpu.md). The research and teammate test guides
are [Pakistani Punjabi fine-tuning](docs/pakistani-punjabi-finetuning-research.md)
and [code switching/diarization](README_TEST_CODE_SWITCHING.md).

```powershell
git clone --branch feature/local-whisper https://github.com/AwanTech095/pulsepak-transcriber.git
cd pulsepak-transcriber
git status --short --branch
```

If the checkout already exists, use `git fetch origin` and
`git pull --ff-only origin feature/local-whisper` after saving any local edits.

## What the repository contains

- Standalone local faster-whisper HTTP service and GPU benchmark tools.
- `backend/run_turbo_qwen_batch.py`: VS Code/PowerShell batch runner. It uses
  Whisper large-v3-turbo with an `ur` hint, then Qwen3-4B to romanize the
  source transcript and produce a Roman-aided English draft.
- `notebooks/turbo_qwen_dummy_local.ipynb`: earlier local Jupyter batch notebook
  that produces Urdu-hint and Qwen English text; the direct script above is
  the current preferred workflow for the three dummy recordings.
- `F26-127.pdf`: project document found in this workspace at handoff.
- Research and implementation history in `README_CHAT.md` and the linked docs.

## What Git does not contain

The repository's `.gitignore` excludes `recordings/`, `outputs/`, `models/`,
virtual environments, local databases, secrets and machine-specific IDE files.
These are **not restored by a Git pull**. Preserve permitted audio and
reference transcripts separately if they are needed for future evaluation.
Current ignored local inputs include `dummy_rec1.mp4` through `dummy_rec3.mp4`
and the consultation recordings. Current ignored outputs include original
Urdu-hint and English drafts under `outputs/dummy-turbo-qwen/`; the model
weights are cached under `models/hf/` on this lab PC. A new machine must
reinstall dependencies and download weights again, or receive an approved
separate copy of the cache. Do not upload consultation audio or patient text to
the repository just to preserve them.

On 2026-10-27, a separate ignored handoff folder was created at
`data/local-handoff-2026-10-27/` on the lab PC. It contains copies of all six
recordings and all 60 saved output files, plus a README and SHA-256 manifest.
The 66 copied source files were hash-verified. Zip or transfer that folder
separately; it is **not** present in this GitHub branch. The downloaded model
cache (~12.85 GB) and reinstallable Python environment (~5.53 GB) were omitted.
No locally fine-tuned weights existed. After cloning, restore the backup's
`recordings/` and `outputs/` directories into the repo root.

## Re-run on a compatible Windows GPU PC

Follow `docs/local-gpu.md` to create `.venv-gpu`, install CUDA-enabled PyTorch,
faster-whisper, Transformers and Accelerate, and supply CUDA/cuDNN libraries.
The [lab package snapshot](docs/lab-gpu-pip-freeze-2026-10-27.txt) records the
actual Python 3.12.4 environment used here (RTX A4000, driver 596.71):
faster-whisper 1.2.1, CTranslate2 4.8.2, PyAV 18.1.0, CUDA PyTorch
2.11.0+cu128, Transformers 5.19.0 and Accelerate 1.15.0. The older
`backend/requirements-gpu-notebook.txt` pins Transformers 4.57.1, so treat
the snapshot as the more accurate record of this PC for the newer VS Code
batch runner. It is a reference snapshot, not proof that reinstalling every
package unchanged on a future GPU/driver will work. Verify CUDA and run a
small smoke test after setup.
On the current RTX A4000 lab PC, run this from a VS Code PowerShell terminal
once the three dummy recordings are present:

```powershell
$env:PATH = 'C:\Program Files\NVIDIA\CUDNN\v9.4\bin\12.6;' + $env:PATH
$env:HF_HOME = 'D:\pulsepak-transcriber_v2\models\hf'
.\.venv-gpu\Scripts\python.exe backend\run_turbo_qwen_batch.py
```

To reuse saved `*.urdu.txt` files without retranscribing the audio, append
`--translate-only`. The script writes `*.urdu.txt`, `*.roman.txt` and
`*.english-roman-aided.txt` under `outputs/dummy-turbo-qwen/`. Existing
`*.english.txt` drafts from the older Qwen route are left intact for comparison.
The English outputs remain unvalidated; review them against audio, especially
medicine names, numbers, negation and omissions.

## Next decision

Before fine-tuning or selecting a production model, obtain consented,
human-checked reference transcripts from distinct speakers and Punjabi areas.
Score large-v3 and turbo on the same clips, distinguish Gurmukhi/Shahmukhi
presentation errors from missed words, and compare English translation paths
against the audio. The GPU service and app backend still require an integration
and deployment decision; the lab PC's deallocation means continuous hosting
should not be assumed.
