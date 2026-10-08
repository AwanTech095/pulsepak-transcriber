"""Adapt the finalized Colab pipeline to a cloned repository on the GPU PC."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    notebook = json.loads((ROOT / "notebooks/pipeline_colab.ipynb").read_text(encoding="utf-8"))
    notebook["cells"][0]["source"] = [
        "# PulsePak local GPU: finalized Whisper large-v3 + conditional Qwen pipeline\n",
        "Run cells in order in the separate GPU environment. This preserves the finalized Colab algorithm.\n",
        "For turbo transcription and cold/warm benchmarks use `backend/benchmark_whisper.py`.\n",
        "This notebook needs CUDA-enabled PyTorch AND CTranslate2's CUDA/cuDNN libraries. See `docs/local-gpu.md`.\n",
        "Results require human review; this notebook is an experiment, not a persistent hosted service.\n",
    ]
    notebook["cells"][1]["source"] = [
        "# 1. Locate the cloned repository and verify the selected kernel.\n",
        "from pathlib import Path\nimport subprocess, sys\n",
        "ROOT = next((p for p in (Path.cwd(), *Path.cwd().parents) if (p / 'backend/whisper_service').is_dir()), None)\n",
        "if ROOT is None:\n    raise RuntimeError('Launch Jupyter from the cloned repository.')\n",
        "OUTPUT_DIR = ROOT / 'outputs' / 'local-pipeline'\n",
        "print('Python:', sys.executable)\nprint('Repository:', ROOT)\n",
        "subprocess.run(['nvidia-smi'], check=True)\n",
    ]
    notebook["cells"][2]["source"] = [
        "# 2. Import maintained helpers from this branch.\n",
        "import torch\n",
        "if not torch.cuda.is_available():\n    raise RuntimeError('Install CUDA-enabled PyTorch in the GPU environment and select its kernel.')\n",
        "sys.path.insert(0, str(ROOT / 'backend'))\n",
        "from colab_worker import process_recording\n",
        "from whisper_service.engine import WhisperEngine\nfrom whisper_service.settings import Settings\n",
        "from text_translation import MODEL_ID as QWEN_ID, split_text, messages_for, review_flags\n",
        "from translation_gate import immediate_reason, gate_messages, parse_gate_label, fallback_decision\n",
        "from gpu_probe import GpuMemoryProbe\n",
        "print('GPU:', torch.cuda.get_device_name(0))\n",
    ]
    notebook["cells"][3]["source"] = [
        "# 3. Edit the path to one permitted recording on THIS GPU PC.\n",
        "input_path = ROOT / 'recordings' / 'sample.wav'\n",
        "WHISPER_LANGUAGE = 'ur'  # Also compare pa, en, or None for automatic detection.\n",
        "SOURCE_DESCRIPTION = 'Punjabi mixed with Urdu and English'\n",
        "FORCE_QWEN_TRANSLATION = False\nresult_paths = None\n",
        "if not input_path.is_file() or not 0 < input_path.stat().st_size <= 25_000_000:\n",
        "    raise ValueError('Set input_path to an existing nonempty recording up to 25 MB.')\n",
        "name = input_path.name\nprint('Input:', input_path)\n",
    ]
    for cell in notebook["cells"][4:]:
        source = "".join(cell["source"])
        source = source.replace('Path("/content/pulsepak_pipeline_results")', 'OUTPUT_DIR')
        source = source.replace('    files.download(str(path))', '    print(path.resolve())')
        source = source.replace('If the browser blocks multiple downloads, use the Colab Files panel:', 'Results saved locally:')
        cell["source"] = source.splitlines(keepends=True)
    # The reused bundle helper historically labels results manual_colab; correct provenance here.
    source = "".join(notebook["cells"][4]["source"])
    source = source.replace('original = whisper_result', 'for key in ("transcription", "translation", "result"):\n    whisper_result[key]["provider"] = "local_gpu_whisper"\noriginal = whisper_result', 1)
    notebook["cells"][4]["source"] = source.splitlines(keepends=True)
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            cell["outputs"] = []
            cell["execution_count"] = None
    notebook["metadata"].pop("colab", None)
    notebook["metadata"]["kernelspec"] = {"display_name": "PulsePak GPU", "language": "python", "name": "pulsepak-gpu"}
    output = ROOT / "notebooks/pipeline_local_gpu.ipynb"
    output.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
