"""Build the separate manual SeamlessM4T v2 Colab notebook."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    cells = []

    def cell(kind, source):
        item = {"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True),
                "id": f"pulsepak-seamless-{len(cells) + 1}"}
        if kind == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("markdown", """# PulsePak — SeamlessM4T v2 Large comparison

Use this **separate** notebook with the same spoken Urdu, Pakistani Punjabi, or English/mixed recordings used for Whisper. Upload one recording directly, or a PulsePak job ZIP. Run cells 1–5 in order on a Colab GPU. It produces original-language text, direct English speech translation, and a combined JSON. The model loads once per session; rerun cells 3–5 for another recording.

**No translation prompt is used.** SeamlessM4T v2 controls text output with `tgt_lang`: `eng` for English, `urd` for Urdu, and `pan` for Punjabi. Both passes process the audio independently; the English pass is not a translation of the first pass's text. The official language list associates Punjabi text with **Gurmukhi**, not Shahmukhi. Inspect script and meaning against the audio. English-looking output is not proof of correct translation.

The notebook decodes audio to mono 16 kHz and processes **all** audio in consecutive 20-second windows. Window boundaries are not word timestamps and can lose context. Default limits: **3600 seconds / 25 MB** for direct audio. An app job ZIP keeps its stored language hint; auto-language ZIP jobs are rejected because this comparison needs an explicit source language. The result is for comparison and human review, not for the current app importer. No speaker labels or medical summaries are generated. Use permitted public recordings only. A free T4 may run out of memory or time; download results before the session ends.

Sources: [Meta model card](https://huggingface.co/facebook/seamless-m4t-v2-large) · [Transformers SeamlessM4T v2 guide](https://huggingface.co/docs/transformers/model_doc/seamless_m4t_v2) · [Colab limits](https://research.google.com/colaboratory/faq.html). Model weights are licensed CC-BY-NC 4.0.
""")
    cell("code", """# 1. Install dependencies on a Colab GPU runtime.
import subprocess
import sys
subprocess.run(["nvidia-smi"], check=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "transformers==4.51.3", "sentencepiece", "av>=14,<19"])
""")
    helper = (ROOT / "backend" / "seamless_experiment.py").read_text(encoding="utf-8")
    cell("code", """# 2. Load the embedded helper and one speech-to-text model on the GPU.
from pathlib import Path
import importlib
import sys
import torch
from transformers import AutoProcessor, SeamlessM4Tv2ForSpeechToText

if not torch.cuda.is_available():
    raise RuntimeError("Choose a Colab GPU runtime; CPU fallback is disabled.")
code_root = Path("/content/pulsepak_seamless")
code_root.mkdir(parents=True, exist_ok=True)
(code_root / "seamless_experiment.py").write_text(""" + repr(helper) + """, encoding="utf-8")
if str(code_root) not in sys.path:
    sys.path.insert(0, str(code_root))
sys.modules.pop("seamless_experiment", None)
importlib.invalidate_caches()
from seamless_experiment import MODEL_ID, process

if "model" in globals():
    del model
    import gc
    gc.collect()
    torch.cuda.empty_cache()
processor = AutoProcessor.from_pretrained(MODEL_ID)
model = SeamlessM4Tv2ForSpeechToText.from_pretrained(MODEL_ID, torch_dtype=torch.float16).to("cuda")
model.eval()
input_path = None
result_path = None
print("Loaded", MODEL_ID, "on", torch.cuda.get_device_name(0))
""")
    cell("code", """# 3. Upload exactly one recording or app job ZIP.
from google.colab import files
input_path = None
result_path = None
language = "pa"  # Spoken input: "pa", "ur", or "en". ZIP jobs use their stored hint.
uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Select exactly one recording or job ZIP.")
name, content = next(iter(uploaded.items()))
suffix = Path(name).suffix.lower()
allowed = {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac", ".zip"}
limit = 26_000_000 if suffix == ".zip" else 25_000_000
if suffix not in allowed or not 0 < len(content) <= limit:
    raise ValueError("Choose supported audio up to 25 MB or a job ZIP up to 26 MB.")
input_path = Path("/content/pulsepak_seamless_input" + suffix)
input_path.write_bytes(content)
del uploaded, content
print("Uploaded", name, "— run cell 4.")
""")
    cell("code", """# 4. Generate original-language text and direct English translation.
result_path = None
if input_path is None:
    raise ValueError("Upload a recording first.")
output_dir = Path("/content/pulsepak_seamless_results")
result_path = process(input_path, output_dir, language, processor, model, torch)
results = __import__("json").loads(result_path.read_text(encoding="utf-8"))
transcription = results["transcription"]
translation = results["translation"]
transcript_path = result_path.with_suffix(".original.txt")
translation_path = result_path.with_suffix(".english.txt")
transcript_path.write_text(transcription["text"], encoding="utf-8")
translation_path.write_text(translation["text"], encoding="utf-8")
print("ORIGINAL TRANSCRIPT (" + transcription["language"] + ")")
print(transcription["text"] or "No text generated.")
print("\\nENGLISH TRANSLATION")
print(translation["text"] or "No text generated.")
print("\\nTranscription timing:", transcription["timings"])
print("Translation timing:", translation["timings"])
print("Saved:", result_path.name)
""")
    cell("code", """# 5. Download JSON and both text files before disconnecting.
if result_path is None:
    raise ValueError("Run cell 4 successfully first.")
files.download(str(result_path))
files.download(str(transcript_path))
files.download(str(translation_path))
# If the browser blocks downloads, use Colab Files > pulsepak_seamless_results.
""")
    notebook = {"cells": cells,
                "metadata": {"accelerator": "GPU", "colab": {"name": "PulsePak SeamlessM4T v2 comparison"},
                             "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                             "language_info": {"name": "python"}},
                "nbformat": 4, "nbformat_minor": 5}
    output = ROOT / "notebooks" / "seamless_colab.ipynb"
    output.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
