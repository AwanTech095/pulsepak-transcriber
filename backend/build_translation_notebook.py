"""Generate a standalone second-stage translation notebook for saved ASR results."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    cells = []
    def cell(kind, source):
        item = {"cell_type": kind, "id": f"translation-{len(cells)}", "metadata": {}, "source": source.splitlines(keepends=True)}
        if kind == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("markdown", """# PulsePak — separate English translation experiment

**Existing Whisper/TransLynx transcript → Qwen3-4B-Instruct → candidate English translation.**
Upload the combined JSON downloaded from either notebook, or an original transcript TXT.
You do not need to process the audio again. The original text and earlier model output are preserved.

Use a **fresh Colab T4 GPU session** so Whisper is not occupying GPU memory.
Run cells 1–5. No API key or paid API is used; free GPU availability still depends on Colab.
The 4B model downloads several GB of weights and is slower than a small translation model.

This is an experiment, not a demonstrated quality improvement. Translation cannot correct
recognition errors reliably. Compare with the audio and a human reference, especially for
negation, names, symptoms, doses, and numbers. Roman Punjabi can look like English to simple
script checks, so all outputs remain marked **needs review**.

No script conversion is applied to the original transcript. This step translates whatever
Whisper or TransLynx actually recognized. Test songs separately from spoken consultations.

[Model and Apache-2.0 license](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
""")
    cell("code", """# 1. Install in a fresh GPU session.
import subprocess, sys
subprocess.run(["nvidia-smi"], check=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", "transformers==4.57.1", "accelerate>=1,<2"])
print("If Colab requests a restart, restart then continue at cell 2.")
""")
    helpers = (ROOT / "backend/text_translation.py").read_text(encoding="utf-8")
    cell("code", helpers + "\n" + """# 2. Load only the text translation model.
import gc, time, hashlib, importlib.metadata
from pathlib import Path
from uuid import uuid4
import torch
from transformers import AutoTokenizer, AutoModelForCausalLM
if not torch.cuda.is_available():
    raise RuntimeError("Select a GPU runtime before continuing.")
if "translation_model" in globals():
    del translation_model
gc.collect()
torch.cuda.empty_cache()
started = time.perf_counter()
tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, trust_remote_code=False)
translation_model = AutoModelForCausalLM.from_pretrained(
    MODEL_ID, torch_dtype=torch.float16, device_map={"": 0},
    use_safetensors=True, trust_remote_code=False,
).eval()
torch.cuda.synchronize()
load_seconds = time.perf_counter() - started
source_text = None
result_paths = None
print("Loaded:", MODEL_ID, "on", torch.cuda.get_device_name(0))
""")
    cell("code", """# 3. Upload an original transcript TXT or a Whisper/TransLynx result JSON.
from google.colab import files
SOURCE_LANGUAGE = "Pakistani Punjabi"  # Also: Urdu / Punjabi mixed with Urdu and English
source_text = None
result_paths = None
uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Choose one transcript or result file.")
input_name, content = next(iter(uploaded.items()))
if not 0 < len(content) <= 2_000_000:
    raise ValueError("Choose a non-empty text/JSON file below 2 MB.")
input_sha256 = hashlib.sha256(content).hexdigest()
suffix = Path(input_name).suffix.lower()
source_document = None
if suffix == ".json":
    source_document = json.loads(content.decode("utf-8-sig"))
    selected_text = original_transcript(source_document)
elif suffix == ".txt":
    selected_text = content.decode("utf-8-sig")
else:
    raise ValueError("Upload TXT or JSON, not audio.")
if not selected_text.strip() or len(selected_text) > 100_000:
    raise ValueError("Choose a transcript containing 1–100,000 characters.")
source_text = selected_text
del uploaded, content
print("ORIGINAL TRANSCRIPT — verify this is the source, not the old English output:")
print(source_text)
""")
    cell("code", """# 4. Translate source chunks while preserving the original text.
result_paths = None
if source_text is None:
    raise ValueError("Upload a transcript first.")
source_chunks = split_text(source_text, tokenizer, max_tokens=512)
translated_chunks = []
MAX_NEW_TOKENS = 768
torch.cuda.synchronize()
started = time.perf_counter()
for index, chunk in enumerate(source_chunks, 1):
    if not chunk.strip():
        translated_chunks.append({"source": chunk, "english": "", "flags": ["human_review_required"]})
        continue
    prompt = tokenizer.apply_chat_template(messages_for(chunk, SOURCE_LANGUAGE), tokenize=False, add_generation_prompt=True)
    inputs = tokenizer(prompt, return_tensors="pt", truncation=False).to("cuda")
    if inputs.input_ids.shape[-1] > 2048:
        raise ValueError("Prompt is too long. Reduce the source chunk size; no text was truncated.")
    with torch.inference_mode():
        output = translation_model.generate(**inputs, max_new_tokens=MAX_NEW_TOKENS,
                                            do_sample=False, pad_token_id=tokenizer.eos_token_id)
    generated = output[0, inputs.input_ids.shape[-1]:]
    english = tokenizer.decode(generated, skip_special_tokens=True).strip()
    eos_ids = translation_model.generation_config.eos_token_id
    eos_ids = eos_ids if isinstance(eos_ids, list) else [eos_ids]
    truncated = len(generated) >= MAX_NEW_TOKENS and generated[-1].item() not in eos_ids
    translated_chunks.append({"source": chunk, "english": english, "flags": review_flags(english, truncated)})
    print(f"Chunk {index}/{len(source_chunks)} translated; review required.")
torch.cuda.synchronize()
translation_seconds = time.perf_counter() - started
candidate = "\\n".join(chunk["english"] for chunk in translated_chunks)
result = {"schema_version": 1, "status": "needs_review", "model": MODEL_ID,
          "model_revision": getattr(translation_model.config, "_commit_hash", None),
          "input_filename": input_name, "input_sha256": input_sha256,
          "source_language": SOURCE_LANGUAGE, "target_language": "English",
          "source_text": source_text, "english_candidate": candidate,
          "chunks": translated_chunks, "original_result": source_document,
          "timings": {"model_load_seconds": load_seconds, "translation_seconds": translation_seconds},
          "runtime": {"dtype": "float16", "device": torch.cuda.get_device_name(0),
                      "versions": {name: importlib.metadata.version(name) for name in ("torch", "transformers")}}}
directory = Path("/content/pulsepak_translation_results")
directory.mkdir(parents=True, exist_ok=True)
run_id = uuid4().hex
json_path = directory / (run_id + ".translation.json")
text_path = directory / (run_id + ".english.txt")
json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
text_path.write_text(candidate, encoding="utf-8")
result_paths = (json_path, text_path)
print("\\nENGLISH CANDIDATE — CHECK AGAINST THE SOURCE:")
print(candidate)
print("Flags:", sorted({flag for chunk in translated_chunks for flag in chunk["flags"]}))
print("Translation seconds:", round(translation_seconds, 2))
""")
    cell("code", """# 5. Download. If the second download is blocked, use Colab's Files panel.
if result_paths is None:
    raise ValueError("Run translation successfully first.")
for path in result_paths:
    files.download(str(path))
""")
    output = ROOT / "notebooks/text_translation_colab.ipynb"
    output.write_text(json.dumps({"nbformat": 4, "nbformat_minor": 5, "cells": cells,
        "metadata": {"accelerator": "GPU", "kernelspec": {"display_name": "Python 3", "name": "python3", "language": "python"}}},
        ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
