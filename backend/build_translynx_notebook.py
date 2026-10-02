"""Build a standalone Colab experiment without changing the main Whisper notebook."""

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    # Embed the existing bounded decoder, without the API or WhisperEngine.
    source = (ROOT / "backend/whisper_service/engine.py").read_text(encoding="utf-8")
    definitions = [ast.get_source_segment(source, node) for node in ast.parse(source).body
                   if isinstance(node, (ast.ClassDef, ast.FunctionDef))
                   and node.name in {"InvalidAudio", "AudioTooLong", "decode_audio"}]
    decoder = "from pathlib import Path\nimport av\nimport numpy as np\n\n" + "\n\n".join(definitions)
    cells = []

    def cell(kind, text):
        item = {"cell_type": kind, "id": f"translynx-{len(cells) + 1}",
                "metadata": {}, "source": text.splitlines(keepends=True)}
        if kind == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("markdown", """# TransLynx — Pakistani Punjabi / Shahmukhi test

Separate experiment for **Ghost3454/translynx-pakistani-punjabi-whisper-small**.
Upload the same recordings you used with large-v3 and compare the original transcripts.

1. Use a fresh Colab GPU runtime (T4 is sufficient to try this small checkpoint).
2. Run setup and model loading once, then upload/transcribe/download.
3. For another recording, rerun cells 3–5; the model remains loaded.

This checkpoint targets **Punjabi speech → Shahmukhi text**, not English translation.
Its saved generation settings use `ur` internally; do not change that to `pa` simply
because the spoken language is Punjabi. We retain the author's generation configuration.

The author reports training on only 500 sentences across seven speakers. Treat results
on songs, spontaneous speech, and medical vocabulary as experiments, not validated accuracy.
This notebook does not convert scripts, correct the model's words, or call a paid API.

Long recordings are processed completely in consecutive **25-second chunks**.
Chunk boundaries can split words and lose context; recorded start/end values are chunk
boundaries, not precise speech timestamps. This differs from large-v3's long-audio decoding.
Defaults: **60 minutes / 100 MB**, editable in cell 3. Use permitted public test recordings.

[Model card](https://huggingface.co/Ghost3454/translynx-pakistani-punjabi-whisper-small)
· [Transformers Whisper docs](https://huggingface.co/docs/transformers/v4.57.1/model_doc/whisper)
""")
    cell("code", """# 1. Install in this Colab runtime only. Start with a fresh session.
import subprocess
import sys
subprocess.run(["nvidia-smi"], check=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q",
                       "transformers==4.57.1", "librosa==0.11.0", "av>=14,<19"])
print("Setup complete. If Colab requests a restart, restart and continue with cell 2.")
""")
    cell("code", """# 2. Load TransLynx once. No large-v3 or faster-whisper is used here.
import gc
import json
import time
import hashlib
import importlib.metadata
from pathlib import Path
from uuid import uuid4
import torch
from transformers import WhisperProcessor, WhisperForConditionalGeneration

MODEL_ID = "Ghost3454/translynx-pakistani-punjabi-whisper-small"
if not torch.cuda.is_available():
    raise RuntimeError("Select a GPU in Runtime > Change runtime type, then rerun this cell.")
if "model" in globals():
    del model
gc.collect()
torch.cuda.empty_cache()
started = time.perf_counter()
processor = WhisperProcessor.from_pretrained(MODEL_ID, trust_remote_code=False)
# Float32 matches the model-card example; this is the small checkpoint.
model = WhisperForConditionalGeneration.from_pretrained(
    MODEL_ID, use_safetensors=True, trust_remote_code=False,
).to("cuda").eval()
torch.cuda.synchronize()
model_load_seconds = time.perf_counter() - started
generation_settings = model.generation_config.to_dict()
print("Model:", MODEL_ID)
print("GPU:", torch.cuda.get_device_name(0))
print("Model dtype:", model.dtype)
print("Saved language:", generation_settings.get("language"))
print("Saved task:", generation_settings.get("task"))
print("Saved decoder IDs:", generation_settings.get("forced_decoder_ids"))
print("Model load seconds:", round(model_load_seconds, 3))
print("The saved Urdu token supports Shahmukhi output; it is not language detection.")
audio_path = None
result_paths = None
""")
    cell("code", """# 3. Upload one audio recording. Adjust these limits if needed.
from google.colab import files
MAX_AUDIO_SECONDS = 3600
MAX_UPLOAD_BYTES = 100_000_000
CHUNK_SECONDS = 25
audio_path = None
result_paths = None  # Never download a previous recording as the new result.
uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Upload exactly one recording.")
original_name, content = next(iter(uploaded.items()))
extension = Path(original_name).suffix.lower()
if extension not in {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac"}:
    raise ValueError("Choose a supported audio file, not a ZIP or notebook.")
if not 0 < len(content) <= MAX_UPLOAD_BYTES:
    raise ValueError("Recording is empty or exceeds MAX_UPLOAD_BYTES.")
audio_sha256 = hashlib.sha256(content).hexdigest()
audio_path = Path("/content/translynx_input" + extension)
audio_path.write_bytes(content)
del uploaded, content
print("Ready:", original_name)
""")
    cell("code", "# 4. Transcribe all audio chunks using the model's saved generation config.\n" + decoder + "\n\n" + '''def transcribe_chunks(audio, chunk_seconds, infer):
    if not 0 < chunk_seconds <= 30:
        raise ValueError("CHUNK_SECONDS must be greater than 0 and at most 30.")
    chunk_samples = int(chunk_seconds * 16000)
    if not chunk_samples or not len(audio):
        raise ValueError("Audio and chunk length must be non-empty.")
    chunks = []
    total = (len(audio) + chunk_samples - 1) // chunk_samples
    for number, start in enumerate(range(0, len(audio), chunk_samples), 1):
        end = min(start + chunk_samples, len(audio))
        text = infer(audio[start:end]).strip()
        chunks.append({"start": start / 16000, "end": end / 16000, "text": text})
        print(f"Chunk {number}/{total} complete ({end / 16000:.1f}s of {len(audio) / 16000:.1f}s)")
    return chunks


def infer_chunk(chunk):
    inputs = processor(chunk, sampling_rate=16000, return_tensors="pt",
                       return_attention_mask=True)
    inputs = {name: tensor.to("cuda") for name, tensor in inputs.items()}
    # Preserve task, language, and repetition guard from the saved generation config.
    with torch.inference_mode():
        generated = model.generate(**inputs)
    return processor.batch_decode(generated, skip_special_tokens=True)[0]


result_paths = None
if audio_path is None:
    raise ValueError("Upload a recording in cell 3 first.")
audio = decode_audio(audio_path, MAX_AUDIO_SECONDS)
torch.cuda.synchronize()
started = time.perf_counter()
chunks = transcribe_chunks(audio, CHUNK_SECONDS, infer_chunk)
torch.cuda.synchronize()
inference_seconds = time.perf_counter() - started
text = " ".join(chunk["text"] for chunk in chunks if chunk["text"]).strip()
result = {
    "model": MODEL_ID,
    "model_revision": getattr(model.config, "_commit_hash", None),
    "task": "transcribe", "intended_language": "Punjabi", "intended_script": "Shahmukhi",
    "generation_settings": generation_settings,
    "filename": original_name, "audio_sha256": audio_sha256,
    "audio_seconds": len(audio) / 16000,
    "text": text, "chunks": chunks, "chunk_seconds": CHUNK_SECONDS,
    "timestamp_note": "Chunk boundaries only, not aligned speech timestamps.",
    "timings": {"session_model_load_seconds": model_load_seconds,
                "inference_seconds": inference_seconds},
    "runtime": {"device": torch.cuda.get_device_name(0), "dtype": str(model.dtype),
                "versions": {name: importlib.metadata.version(name)
                             for name in ("torch", "transformers", "av", "numpy")}},
}
output_dir = Path("/content/translynx_results")
output_dir.mkdir(parents=True, exist_ok=True)
run_id = uuid4().hex
json_path = output_dir / (run_id + ".translynx.json")
text_path = output_dir / (run_id + ".shahmukhi.txt")
json_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
text_path.write_text(text, encoding="utf-8")
result_paths = (json_path, text_path)
print("\\nTRANS LYNX TRANSCRIPT — target script: Shahmukhi")
from IPython.display import display, HTML
from html import escape
display(HTML('<div dir="rtl" style="font-size:22px;white-space:pre-wrap">' + escape(text) + '</div>'))
print("Audio seconds:", round(result["audio_seconds"], 2))
print("Inference seconds:", round(inference_seconds, 2))
print("Saved:", json_path.name, text_path.name)
if not text:
    print("No text was produced. Check the recording and model output.")
''')
    cell("code", """# 5. Download the transcript and full experiment result.
if result_paths is None:
    raise ValueError("Run cell 4 successfully first.")
for path in result_paths:
    files.download(str(path))
# If your browser blocks the second download, use Colab's Files panel:
# translynx_results > right-click a file > Download.
""")
    notebook = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
                "metadata": {"accelerator": "GPU", "colab": {"name": "TransLynx Shahmukhi test"},
                             "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                             "language_info": {"name": "python"}}}
    output = ROOT / "notebooks/translynx_colab.ipynb"
    output.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
