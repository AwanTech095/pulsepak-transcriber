"""Generate the standalone notebook from the same code tested locally."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    sources = {name: (ROOT / "backend" / name).read_text(encoding="utf-8") for name in (
        "whisper_service/__init__.py", "whisper_service/settings.py", "whisper_service/engine.py", "colab_worker.py"
    )}
    cells = []

    def cell(kind, source):
        item = {"cell_type": kind, "metadata": {}, "source": source.splitlines(keepends=True),
                "id": f"pulsepak-{len(cells) + 1}"}
        if kind == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("markdown", """# PulsePak — original transcript and English translation

Start with a recording directly; the application is not required. A PulsePak job ZIP is also supported for later app integration. This notebook processes one recording when you run a cell. No server, tunnel, API key, Drive mount, or background polling is needed.

1. Select **Runtime → Change runtime type → T4 GPU** (subject to free availability).
2. Run setup once per session.
3. Upload one recording (or an app job ZIP), run transcription, and download text/JSON.
4. For an app job ZIP only: import the result JSON into its matching job later.

Public test recordings only for this prototype; default maximum **3600 seconds / 25 MB**. Urdu, Punjabi, and English/mixed speech accuracy must be evaluated; no speaker labels or medical summaries are generated. Each recording produces an original-language transcript and a separate English translation. The model loads once. With prompting enabled it runs three passes: original transcription, baseline translation, and prompted translation for comparison. The first run downloads Whisper large-v3 weights; turbo is not trained for translation. This comparison uses GPU float16 precision, original audio input, beam_size=5, vad_filter=True, and the library default temperature, matching the supplied working example. The prompted pass uses an editable structured initial_prompt. Whisper treats it as decoder context, not chat instructions; it still translates audio, not the preceding transcript. It may echo instructions or still Romanize speech. No quality improvement is assumed. Later recordings reuse the model during the same session. Free sessions can end; download results before disconnecting.

[Whisper translation support](https://github.com/openai/whisper#command-line-usage) · [Colab usage limits](https://research.google.com/colaboratory/faq.html) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper)
""")
    cell("code", """# 1. Install dependencies on Colab (not on your laptop).
import subprocess
import sys
subprocess.run(["nvidia-smi"], check=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "faster-whisper==1.2.1", "av>=14,<19"])
""")
    cell("code", """# 2. Load the project code embedded in this notebook.
from pathlib import Path
import sys
import importlib
""" + "SOURCES = " + repr(sources) + "\n" + """code_root = Path("/content/pulsepak_manual")
for name, source in SOURCES.items():
    target = code_root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
if str(code_root) not in sys.path:
    sys.path.insert(0, str(code_root))
importlib.invalidate_caches()
# Refresh embedded modules if this setup cell is rerun in an existing session.
for module_name in ("colab_worker", "whisper_service.engine", "whisper_service.settings", "whisper_service"):
    sys.modules.pop(module_name, None)
# Release a previously loaded model before initializing this one.
if "engine" in globals():
    del engine
import gc
gc.collect()
from colab_worker import process_bundle, process_recording
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings
engine = WhisperEngine(Settings(
    token="manual-not-a-server-" + "x" * 32, max_audio_seconds=3600,
    model_path="large-v3", task="translate", compute_type="float16",
    original_audio_input=True, temperature=None,
))
input_path = None
result_path = None
print("Ready. Upload a recording below; the model loads on the first transcription.")
""")
    cell("code", """# 3. Upload one recording, or a job ZIP exported by PulsePak.
from google.colab import files
input_path = None
result_path = None  # Prevent downloading a previous recording's result.
language = "pa"  # INPUT speech: "ur" for Urdu, "pa" for Punjabi, "en" for English. Both original-language and English outputs are generated. ZIP jobs use their stored language hint.
# Experimental context for the translation pass. Set False for the earlier two-pass run.
TRY_TRANSLATION_PROMPT = True
TRANSLATION_PROMPT = (
    "Task: translate the spoken Punjabi or Urdu into English. "
    "Output: English sentences conveying the meaning, not Romanized Punjabi or Urdu. "
    "Preserve names, numbers, negation, and uncertainty. "
    "Do not summarize, add facts, or repeat these instructions."
)
uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Select exactly one recording or PulsePak job ZIP.")
name, content = next(iter(uploaded.items()))
suffix = Path(name).suffix.lower()
allowed = {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac", ".zip"}
limit = 26_000_000 if suffix == ".zip" else 25_000_000
if suffix not in allowed or not 0 < len(content) <= limit:
    raise ValueError("Choose supported audio up to 25 MB, or a PulsePak job ZIP up to 26 MB.")
input_path = Path("/content/pulsepak_input" + suffix)
input_path.write_bytes(content)
del uploaded, content
print("Uploaded. Run the next cell to transcribe this recording.")
""")
    cell("code", """# 4. Produce the original transcript AND English translation with one loaded model.
result_path = None
if input_path is None:
    raise ValueError("Upload a recording first.")
if language not in {"auto", "pa", "ur", "en"}:
    raise ValueError("Use auto, pa, ur, or en for language.")
output_dir = Path("/content/pulsepak_results")
prompt = TRANSLATION_PROMPT if TRY_TRANSLATION_PROMPT else None
prompted_path = None
if input_path.suffix == ".zip":
    result_path = process_bundle(input_path, output_dir, engine, both=True, translation_prompt=prompt)
else:
    result_path = process_recording(input_path, output_dir, None if language == "auto" else language, engine, both=True, translation_prompt=prompt)
import json
results = json.loads(result_path.read_text(encoding="utf-8"))
transcription = results["transcription"]
translation = results["translation"]
transcript_path = result_path.with_suffix(".original.txt")
translation_path = result_path.with_suffix(".english.txt")
transcript_path.write_text(transcription["text"], encoding="utf-8")
translation_path.write_text(translation["text"], encoding="utf-8")
print("ORIGINAL TRANSCRIPT (" + transcription["language"] + ")")
print(transcription["text"] or "No speech was detected.")
print("\\nENGLISH TRANSLATION")
print(translation["text"] or "No speech was detected.")
print("\\nRuntime settings:", translation["runtime"])
print("\\nTranscription timing:", transcription["timings"])
print("Translation timing:", translation["timings"])
if "prompted_translation" in results:
    prompted = results["prompted_translation"]
    prompted_path = result_path.with_suffix(".prompted-english.txt")
    prompted_path.write_text(prompted["text"], encoding="utf-8")
    print("PROMPTED ENGLISH CANDIDATE — compare meaning with the baseline:")
    print(prompted["text"] or "No speech was detected.")
    print("Prompt:", TRANSLATION_PROMPT)
    print("Prompted timing:", prompted["timings"])
print("Saved:", result_path.name)
""")
    cell("code", """# 5. Download the combined JSON and both text files before disconnecting.
if result_path is None:
    raise ValueError("Run transcription successfully first.")
files.download(str(result_path))
files.download(str(transcript_path))
files.download(str(translation_path))
if prompted_path is not None:
    files.download(str(prompted_path))
# If the browser blocks additional downloads, use Colab's Files panel:
# pulsepak_results → right-click the result → Download.
""")
    notebook = {"cells": cells, "metadata": {"accelerator": "GPU", "colab": {"name": "PulsePak transcript and translation"},
                "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
                "language_info": {"name": "python"}}, "nbformat": 4, "nbformat_minor": 5}
    output = ROOT / "notebooks" / "manual_colab.ipynb"
    output.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
