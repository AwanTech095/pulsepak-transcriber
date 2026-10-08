# Local Whisper GPU pilot

Branch: `feature/local-whisper`. The API/Gemini application continues on `main`.
This branch inherits the existing application but has independent launchers,
dependencies, output folders, and port 8002. No Gemini/OpenAI key is needed here.
It is a development pilot; automatic startup, remote HTTPS access, and uptime are
not yet configured or verified on the lab PC.

## 1. Clone on the GPU PC

Install Git and Python 3.12 if missing, with the lab administrator's help.
Open a terminal in the folder where you want the project:

```powershell
git clone --branch feature/local-whisper https://github.com/AwanTech095/pulsepak-transcriber.git pulsepak-whisper
cd pulsepak-whisper
git branch --show-current
nvidia-smi
nvidia-smi --query-gpu=index,name,memory.total,memory.free,driver_version --format=csv
```

If already cloned, first run `git status`; commit your own work before switching:

```powershell
git fetch origin
git switch feature/local-whisper
git pull --ff-only origin feature/local-whisper
```

Audio and results are ignored by Git. Copy permitted recordings separately into
`recordings/`. Do not copy the development PC's Python environment to the lab PC.
These tools use CUDA device 0; on a multi-GPU PC ask which device is allocated
before running. Memory samples are device-wide, include other users' processes,
and may miss brief peaks. Do not stop another user's GPU process.

## 2. Create a separate environment

Windows PowerShell, from the repository root:

```powershell
py -3.12 -m venv .venv-gpu
.\.venv-gpu\Scripts\python.exe -m pip install --upgrade pip
.\.venv-gpu\Scripts\python.exe -m pip install -r backend/requirements-gpu.txt
```

Linux equivalents:

```bash
python3 -m venv .venv-gpu
.venv-gpu/bin/python -m pip install --upgrade pip
.venv-gpu/bin/python -m pip install -r backend/requirements-gpu.txt
```

CUDA prerequisites must be checked independently of Python installation.
The [faster-whisper GPU guide](https://github.com/SYSTRAN/faster-whisper#gpu)
specifies cuBLAS for CUDA 12 and cuDNN 9 for current CTranslate2 versions.
Ask the lab administrator to provide compatible libraries and expose their DLL
directory through PATH on Windows, or library directories through LD_LIBRARY_PATH
on Linux, before launching Python. `nvidia-smi` alone does not verify these libraries.
Do not replace shared lab drivers without the administrator's involvement.

## 3. First test: transcription benchmark

Put one permitted recording at `recordings/sample.wav` (other supported audio
formats, including MP4, also work). Run from the repository root:

```powershell
.\.venv-gpu\Scripts\python.exe backend/benchmark_whisper.py recordings/sample.wav --model large-v3-turbo --language ur --runs 3
```

Then compare full large-v3 on exactly the same recording:

```powershell
.\.venv-gpu\Scripts\python.exe backend/benchmark_whisper.py recordings/sample.wav --model large-v3 --language ur --runs 3
```

For the direct English translation comparison, use large-v3 with `--translate`.
Turbo is transcription-only in this workflow; it must not be substituted into
the finalized dual-pass notebook. Compare `--language pa` and `--language auto`
deliberately; neither guarantees Shahmukhi output.

Each command keeps one model instance loaded across runs, saves JSON/TXT under
`outputs/whisper-benchmarks/<run-id>/`, and records inference timing, model loading,
audio duration, sampled GPU 0 memory, hardware and package versions. The first
request may include weight download as well as loading; warm runs omit model
loading. Limits: 25 MB input and 3600 seconds decoded audio. Failures are errors,
never silent CPU fallback. Keep benchmark results outside Git.

## 4. Finalized Whisper + Qwen notebook on this PC

`notebooks/pipeline_colab.ipynb` remains the finalized manual Colab experiment.
`notebooks/pipeline_local_gpu.ipynb` adapts it to local file paths and maintained
repository helpers. Both use Whisper large-v3, default language hint `ur`, direct
English translation, and conditional Qwen3-4B translation of the original text.
Models load sequentially. Translation remains unvalidated and requires review.

Install a CUDA-enabled PyTorch build selected for the lab OS/driver using the
[official PyTorch installer](https://pytorch.org/get-started/locally/), in
`.venv-gpu`. Use that environment's Python with the install command instead of
an unrelated global pip. PyTorch CUDA support and CTranslate2 library support
both need to work; one does not prove the other.

Then:

```powershell
.\.venv-gpu\Scripts\python.exe -m pip install -r backend/requirements-gpu-notebook.txt
.\.venv-gpu\Scripts\python.exe -c "import torch; print(torch.__version__); print(torch.cuda.is_available())"
.\.venv-gpu\Scripts\python.exe -m ipykernel install --sys-prefix --name pulsepak-gpu --display-name "PulsePak GPU"
.\.venv-gpu\Scripts\python.exe -m jupyterlab
```

Open `notebooks/pipeline_local_gpu.ipynb`, select **PulsePak GPU**, edit cell 3's
recording path, and run cells in order. Outputs stay in `outputs/local-pipeline/`.
The notebook uses GPU 0; reserve sufficient free memory for Qwen as well as
Whisper. Initial weight downloads require internet; later offline operation must
be verified with the cached models. This is not a fine-tuning notebook.

If maintaining the notebook, edit its generator and rebuild:

```powershell
.\.venv-gpu\Scripts\python.exe backend/build_local_pipeline_notebook.py
```

## 5. Independent service test

Start a separate terminal at the repository root:

```powershell
.\.venv-gpu\Scripts\python.exe backend/run_whisper_service.py --model large-v3-turbo
```

Enter a private token of at least 32 ASCII characters when prompted. It is kept
in the process environment, not saved in the repository. In a second terminal:

```powershell
.\.venv-gpu\Scripts\python.exe backend/check_whisper.py --url http://127.0.0.1:8002
.\.venv-gpu\Scripts\python.exe backend/check_whisper.py --url http://127.0.0.1:8002 --audio recordings/sample.wav --language ur --timeout 900
```

Enter the same token. The health endpoint does not load or prove the model works;
the first successful transcription does. The worker retains the model between
requests, accepts one request at a time, rejects concurrent work with HTTP 429,
and deletes temporary uploads. This service returns original transcription and
segments, not the notebook's combined Qwen translation report.

It binds only to localhost. Through AnyDesk, run these commands on the lab PC.
Other computers cannot yet call this endpoint directly. Remote app access needs
an administrator-approved VPN/tunnel or authenticated HTTPS deployment. AnyDesk
is for administration, rather than the app's audio-upload transport.

Disconnecting AnyDesk normally leaves the process running, but closing its
terminal, signing out, sleeping, or rebooting can stop it. Persistent startup,
restart recovery, overnight power/internet, shared-GPU policy and monitoring are
separate hosting milestones. Do not assume 24/7 availability from one test.

## 6. What to evaluate before integration or fine-tuning

Use the same reviewed Urdu, Punjabi and mixed consultation clips as the API
baseline. Include short and multi-minute speech. Record transcription errors
(especially medicines, numbers, negation), translation meaning separately, cold
and warm latency, memory and failures. Songs remain separate stress tests.
Test overnight access, restart recovery and external service access independently.
Fine-tuning requires a separate labelled training dataset and held-out speakers;
the existing inference notebooks do not train the model.

## 7. Continue work on two machines

On the GPU PC, commit only source changes on `feature/local-whisper`:

```powershell
git status
git add <specific-source-files>
git commit -m "Describe the local GPU change"
git push origin feature/local-whisper
```

Before working on another PC, pull with `git pull --ff-only`. If it reports
divergence, reconcile commits rather than force-pushing. The existing development
PC stays on `main` for the API app. Deliberately merge or cherry-pick shared fixes;
branch separation does not automatically synchronize improvements.
