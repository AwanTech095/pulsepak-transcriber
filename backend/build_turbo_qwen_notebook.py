"""Build the local batch notebook for turbo transcription and Qwen translation."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def cell(kind: str, source: str, name: str) -> dict:
    result = {
        "cell_type": kind,
        "id": name,
        "metadata": {},
        "source": source.splitlines(keepends=True),
    }
    if kind == "code":
        result.update(execution_count=None, outputs=[])
    return result


cells = [
    cell("markdown", """# Three recordings: Whisper turbo + Qwen English translation

Run this notebook **on the lab GPU PC** from the repository root. It processes
`recordings/dummy_rec1.mp4`, `dummy_rec2.mp4`, and `dummy_rec3.mp4`.

Whisper large-v3-turbo transcribes with the `ur` language hint. Qwen3-4B-Instruct-2507
then translates that saved text into English. Qwen is a **text** translator here;
the English file is not a direct audio translation. Both outputs are drafts and
need listening review, especially medicine names, numbers, omissions, and negation.

Before opening Jupyter, use a PowerShell terminal at the repository root:

```powershell
$env:PATH = 'C:\\Program Files\\NVIDIA\\CUDNN\\v9.4\\bin\\12.6;' + $env:PATH
$env:HF_HOME = 'D:\\pulsepak-transcriber_v2\\models\\hf'
.\\.venv-gpu\\Scripts\\python.exe -m jupyterlab
```

Select the **PulsePak GPU** kernel. If Jupyter or CUDA PyTorch is missing, follow
[`docs/local-gpu.md`](../docs/local-gpu.md), section 4. Run the cells in order.
The first Qwen run may download its weights. Source recordings and results stay
on this PC under `outputs/dummy-turbo-qwen/`.
""", "turbo-qwen-intro"),
    cell("code", """# 1. Verify paths and the GPU; edit only this list to process other files.
from pathlib import Path
import sys
import subprocess

ROOT = next((p for p in (Path.cwd(), *Path.cwd().parents)
             if (p / "backend/whisper_service").is_dir()), None)
if ROOT is None:
    raise RuntimeError("Start Jupyter from the repository root.")
sys.path.insert(0, str(ROOT / "backend"))

RECORDINGS = [ROOT / "recordings" / f"dummy_rec{i}.mp4" for i in (1, 2, 3)]
OUTPUT_DIR = ROOT / "outputs" / "dummy-turbo-qwen"
SOURCE_LANGUAGE = "Punjabi mixed with Urdu and English"
for path in RECORDINGS:
    if not path.is_file() or not 0 < path.stat().st_size <= 25_000_000:
        raise ValueError(f"Missing, empty, or over 25 MB: {path}")

import torch
if not torch.cuda.is_available():
    raise RuntimeError("Select a kernel with CUDA-enabled PyTorch; see docs/local-gpu.md.")
subprocess.run(["nvidia-smi"], check=True)
print("Python:", sys.executable)
print("GPU:", torch.cuda.get_device_name(0))
print("Inputs:", *[p.name for p in RECORDINGS], sep="\\n  ")
print("Output folder:", OUTPUT_DIR)
""", "turbo-qwen-setup"),
    cell("code", """# 2. Transcribe all three recordings with ONE loaded Whisper turbo model.
import gc
import json
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings

OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
engine = WhisperEngine(Settings(
    token="manual-not-a-server-" + "x" * 32,
    model_path="large-v3-turbo", task="transcribe", max_audio_seconds=3600,
    compute_type="float16", original_audio_input=True, temperature=None,
))
try:
    for audio_path in RECORDINGS:
        result = engine.transcribe(audio_path, "ur")
        if not result["text"].strip():
            raise RuntimeError(f"No speech transcribed from {audio_path.name}; check the audio.")
        urdu_path = OUTPUT_DIR / f"{audio_path.stem}.urdu.txt"
        urdu_path.write_text(result["text"], encoding="utf-8")
        print(f"Saved {urdu_path.name} | {result['timings']['transcription_seconds']} s")
finally:
    engine.model = None
    del engine
    gc.collect()
    torch.cuda.empty_cache()

print("Three Urdu-hint transcript files are ready. Listen and review before using the English drafts.")
""", "turbo-qwen-transcribe"),
    cell("code", """# 3. Translate each saved turbo transcript with ONE loaded Qwen text model.
# Re-run this cell alone if you want to retry translation; it reads the saved Urdu files.
from transformers import AutoTokenizer, AutoModelForCausalLM
from text_translation import MODEL_ID, split_text, messages_for, review_flags

urdu_paths = [OUTPUT_DIR / f"{path.stem}.urdu.txt" for path in RECORDINGS]
for path in urdu_paths:
    if not path.is_file() or not path.read_text(encoding="utf-8").strip():
        raise FileNotFoundError(f"Run the transcription cell first: {path}")

tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, trust_remote_code=False)
model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID, torch_dtype=torch.float16, device_map={"": 0},
    use_safetensors=True, trust_remote_code=False,
).eval()

def translate_chunk(chunk):
    prompt = tokenizer.apply_chat_template(
        messages_for(chunk, SOURCE_LANGUAGE), tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, return_tensors="pt", truncation=False).to("cuda")
    if inputs.input_ids.shape[-1] > 2048:
        raise ValueError("Qwen prompt exceeds 2048 tokens; reduce the chunk size.")
    max_new_tokens = 768
    with torch.inference_mode():
        output = model.generate(**inputs, max_new_tokens=max_new_tokens,
                                do_sample=False, pad_token_id=tokenizer.eos_token_id)
    generated = output[0, inputs.input_ids.shape[-1]:]
    english = tokenizer.decode(generated, skip_special_tokens=True).strip()
    eos_ids = model.generation_config.eos_token_id
    eos_ids = eos_ids if isinstance(eos_ids, list) else [eos_ids]
    truncated = len(generated) >= max_new_tokens and generated[-1].item() not in eos_ids
    return english, review_flags(english, truncated)

try:
    for urdu_path in urdu_paths:
        original = urdu_path.read_text(encoding="utf-8")
        chunks = split_text(original, tokenizer, max_tokens=512)
        translated = []
        flags = []
        for number, chunk in enumerate(chunks, 1):
            if not chunk.strip():
                translated.append("")
                continue
            english, chunk_flags = translate_chunk(chunk)
            translated.append(english)
            flags.extend(flag for flag in chunk_flags if flag != "human_review_required")
            print(f"{urdu_path.name}: translated chunk {number}/{len(chunks)}")
        english_text = "\\n".join(translated)
        if not english_text.strip():
            raise RuntimeError(f"Qwen returned empty English for {urdu_path.name}")
        english_path = OUTPUT_DIR / urdu_path.name.replace(".urdu.txt", ".english.txt")
        english_path.write_text(english_text, encoding="utf-8")
        print("Saved:", english_path)
        if flags:
            print("Review flags:", sorted(set(flags)))
finally:
    del model, tokenizer
    gc.collect()
    torch.cuda.empty_cache()

print("Done. Each recording now has one .urdu.txt and one .english.txt in", OUTPUT_DIR)
""", "turbo-qwen-translate"),
]

notebook = {
    "nbformat": 4,
    "nbformat_minor": 5,
    "cells": cells,
    "metadata": {
        "accelerator": "GPU",
        "kernelspec": {"display_name": "PulsePak GPU", "language": "python", "name": "pulsepak-gpu"},
        "language_info": {"name": "python"},
    },
}

target = ROOT / "notebooks" / "turbo_qwen_dummy_local.ipynb"
target.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
print(target)
