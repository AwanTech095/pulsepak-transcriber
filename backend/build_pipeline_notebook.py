"""Build the single-session Whisper + conditional Qwen Colab experiment."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def build():
    sources = {name: (ROOT / "backend" / name).read_text(encoding="utf-8") for name in (
        "whisper_service/__init__.py", "whisper_service/settings.py",
        "whisper_service/engine.py", "colab_worker.py", "text_translation.py",
        "translation_gate.py", "gpu_probe.py",
    )}
    cells = []

    def cell(kind, source):
        item = {"cell_type": kind, "id": f"pulsepak-pipeline-{len(cells) + 1}",
                "metadata": {}, "source": source.splitlines(keepends=True)}
        if kind == "code":
            item.update(execution_count=None, outputs=[])
        cells.append(item)

    cell("markdown", """# PulsePak: Whisper large-v3 → English check → Qwen when needed

This is the **single Colab notebook** for the proposed GPU pipeline. Run cells 1–6 in order on a GPU runtime. Upload one permitted audio recording. The default Whisper input-language hint is **`ur`**, including for Pakistani Punjabi experiments; change it deliberately for comparisons. This does not convert Punjabi output to Shahmukhi or guarantee correct language recognition.

Whisper large-v3 makes two audio passes: original transcript and direct English translation. If the translation is empty, uses Urdu/Gurmukhi script, or Qwen judges any Latin-text chunk non-English or uncertain, Qwen translates the **original transcript**. The notebook preserves the original, Whisper translation, language-check results, final candidate, timings, and model metadata. All results need human review against the audio; the language check cannot establish semantic accuracy or detect every Roman Punjabi failure. `FORCE_QWEN_TRANSLATION` lets you evaluate the fallback even when the checker accepts Whisper's English.

Only one model is resident on the GPU at a time to fit modest GPUs. Loading Qwen for the Latin-text check still incurs download, memory, and time even when its translation is not used. The first run downloads both model weights. The direct-upload limit is 25 MB and 3600 seconds; the local app's job ZIP limit is shorter. This notebook accepts direct audio only, and its JSON is **not** ready for the current local app importer.

Use public/test recordings with permission. Record recognition and translation errors separately, especially negation, names, numbers, and medical terms. Songs are stress tests, not consultation benchmarks.
""")
    cell("code", """# 1. Install dependencies in a Colab GPU runtime.
import subprocess, sys
subprocess.run(["nvidia-smi"], check=True)
subprocess.check_call([sys.executable, "-m", "pip", "install", "-q",
                       "faster-whisper==1.2.1", "av>=14,<19",
                       "transformers==4.57.1", "accelerate>=1,<2"])
print("If Colab requests a runtime restart, restart and continue at cell 2.")
""")
    cell("code", """# 2. Embed tested project helpers. No GitHub clone or API key is needed.
from pathlib import Path
import importlib, sys, torch
if not torch.cuda.is_available():
    raise RuntimeError("Select a GPU runtime before continuing.")
""" + "SOURCES = " + repr(sources) + "\n" + """code_root = Path("/content/pulsepak_pipeline_code")
for name, source in SOURCES.items():
    target = code_root / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(source, encoding="utf-8")
if str(code_root) not in sys.path:
    sys.path.insert(0, str(code_root))
for name in ("colab_worker", "whisper_service.engine", "whisper_service.settings",
             "whisper_service", "text_translation", "translation_gate", "gpu_probe"):
    sys.modules.pop(name, None)
importlib.invalidate_caches()
from colab_worker import process_recording
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings
from text_translation import MODEL_ID as QWEN_ID, split_text, messages_for, review_flags
from translation_gate import immediate_reason, gate_messages, parse_gate_label, fallback_decision
from gpu_probe import GpuMemoryProbe
print("Helpers loaded on", torch.cuda.get_device_name(0))
""")
    cell("code", """# 3. Upload one recording. Set language and fallback controls here.
from google.colab import files
WHISPER_LANGUAGE = "ur"  # Default requested for both Urdu and Punjabi tests. Optional: pa, en, or None (auto).
SOURCE_DESCRIPTION = "Punjabi mixed with Urdu and English"  # Qwen prompt; choose Urdu or Pakistani Punjabi if known.
FORCE_QWEN_TRANSLATION = False
input_path = None
result_paths = None
uploaded = files.upload()
if len(uploaded) != 1:
    raise ValueError("Select exactly one audio recording.")
name, content = next(iter(uploaded.items()))
suffix = Path(name).suffix.lower()
allowed = {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac"}
if suffix not in allowed or not 0 < len(content) <= 25_000_000:
    raise ValueError("Choose supported audio no larger than 25 MB.")
if WHISPER_LANGUAGE not in {"ur", "pa", "en", None}:
    raise ValueError("Use ur, pa, en, or None for Whisper language.")
input_path = Path("/content/pulsepak_pipeline_input" + suffix)
input_path.write_bytes(content)
del uploaded, content
print("Uploaded", name, "with Whisper language hint", WHISPER_LANGUAGE)
""")
    cell("code", """# 4. Whisper transcription and direct translation. Release its GPU weights afterward.
import gc, json, time, hashlib, importlib.metadata
if input_path is None:
    raise ValueError("Upload audio first.")
result_paths = None
engine = WhisperEngine(Settings(
    token="manual-not-a-server-" + "x" * 32,
    max_audio_seconds=3600, model_path="large-v3", task="translate",
    compute_type="float16", original_audio_input=True, temperature=None,
))
started = time.perf_counter()
whisper_probe = GpuMemoryProbe().start()
whisper_path = process_recording(input_path, Path("/content/pulsepak_pipeline_results"),
                                WHISPER_LANGUAGE, engine, both=True)
whisper_seconds = time.perf_counter() - started
whisper_peak_mb = whisper_probe.stop()
whisper_result = json.loads(whisper_path.read_text(encoding="utf-8"))
original = whisper_result["transcription"]["text"]
whisper_english = whisper_result["translation"]["text"]
if not original.strip():
    print("Whisper found no speech. Review audio; no text translation can recover missing words.")
if hasattr(engine, "model"):
    engine.model = None
del engine
gc.collect()
torch.cuda.empty_cache()
print("ORIGINAL TRANSCRIPT:\\n", original)
print("\\nWHISPER ENGLISH CANDIDATE:\\n", whisper_english)
print("\\nWhisper time, including model load:", round(whisper_seconds, 2), "seconds")
print("Approximate GPU memory high point:", whisper_peak_mb, "MiB")
""")
    cell("code", """# 5. Judge the language and conditionally translate the ORIGINAL transcript with Qwen.
from transformers import AutoTokenizer, AutoModelForCausalLM
result_paths = None
if "whisper_result" not in globals():
    raise ValueError("Run the Whisper cell first.")
gate_chunks = []
qwen_chunks = []
qwen_seconds = 0.0
qwen_load_seconds = 0.0
reason = immediate_reason(whisper_english)
need_qwen = bool(original.strip())
# Qwen judges Latin-text candidates and translates only when the gate requests fallback.
if need_qwen:
    qwen_probe = GpuMemoryProbe().start()
    started = time.perf_counter()
    tokenizer = AutoTokenizer.from_pretrained(QWEN_ID, trust_remote_code=False)
    qwen = AutoModelForCausalLM.from_pretrained(
        QWEN_ID, torch_dtype=torch.float16, device_map={"": 0},
        use_safetensors=True, trust_remote_code=False,
    ).eval()
    torch.cuda.synchronize()
    qwen_load_seconds = time.perf_counter() - started

    def generate_reply(messages, max_new_tokens):
        prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        inputs = tokenizer(prompt, return_tensors="pt", truncation=False).to("cuda")
        if inputs.input_ids.shape[-1] > 2048:
            raise ValueError("Prompt exceeds 2048 tokens; source was not truncated.")
        with torch.inference_mode():
            output = qwen.generate(**inputs, max_new_tokens=max_new_tokens,
                                   do_sample=False, pad_token_id=tokenizer.eos_token_id)
        generated = output[0, inputs.input_ids.shape[-1]:]
        text = tokenizer.decode(generated, skip_special_tokens=True).strip()
        eos_ids = qwen.generation_config.eos_token_id
        eos_ids = eos_ids if isinstance(eos_ids, list) else [eos_ids]
        truncated = len(generated) >= max_new_tokens and generated[-1].item() not in eos_ids
        return text, truncated

    started = time.perf_counter()
    if reason is None:
        for chunk in split_text(whisper_english, tokenizer, max_tokens=256):
            if not chunk.strip():
                continue
            response, truncated = generate_reply(gate_messages(chunk), 16)
            label = "UNCERTAIN" if truncated else parse_gate_label(response)
            gate_chunks.append({"text": chunk, "label": label, "raw_response": response})
        use_fallback, reason = fallback_decision(whisper_english, [c["label"] for c in gate_chunks])
    else:
        use_fallback = True
    if FORCE_QWEN_TRANSLATION:
        use_fallback, reason = True, "forced_comparison"
    qwen_candidate = None
    if use_fallback:
        for chunk in split_text(original, tokenizer, max_tokens=512):
            if not chunk.strip():
                qwen_chunks.append({"source": chunk, "english": "", "flags": ["human_review_required"]})
                continue
            english, truncated = generate_reply(messages_for(chunk, SOURCE_DESCRIPTION), 768)
            qwen_chunks.append({"source": chunk, "english": english,
                                "flags": review_flags(english, truncated)})
        qwen_candidate = "\\n".join(c["english"] for c in qwen_chunks)
    torch.cuda.synchronize()
    qwen_seconds = time.perf_counter() - started
    qwen_peak_mb = qwen_probe.stop()
    qwen_revision = getattr(qwen.config, "_commit_hash", None)
    del qwen, tokenizer
    gc.collect()
    torch.cuda.empty_cache()
else:
    # No original transcript: keep the Whisper candidate, but flag it for review.
    use_fallback = False
    reason = "empty_original_transcript"
    qwen_candidate = None
    qwen_revision = None
    qwen_peak_mb = None

final_candidate = qwen_candidate if use_fallback else whisper_english
print("ROUTE:", "Qwen translation" if use_fallback else "Whisper translation", "|", reason)
print("\\nFINAL ENGLISH CANDIDATE — VERIFY AGAINST AUDIO:\\n", final_candidate)
print("\\nQwen load/check/translation seconds:", round(qwen_load_seconds, 2), round(qwen_seconds, 2))
print("Approximate Qwen GPU memory high point:", qwen_peak_mb, "MiB")
""")
    cell("code", """# 6. Save and download complete evidence and separate text files.
if "final_candidate" not in globals():
    raise ValueError("Run the language-check/fallback cell first.")
directory = Path("/content/pulsepak_pipeline_results")
directory.mkdir(parents=True, exist_ok=True)
stem = whisper_result["job_id"]
report = {
    "schema_version": 1, "status": "needs_review", "job_id": stem,
    "input_filename": name, "audio_sha256": whisper_result["audio_sha256"],
    "whisper_language_hint": WHISPER_LANGUAGE,
    "source_description_for_qwen": SOURCE_DESCRIPTION,
    "original_transcript": whisper_result["transcription"],
    "whisper_translation": whisper_result["translation"],
    "language_gate": {"reason": reason, "checks": gate_chunks,
                      "note": "Language judgment is not a semantic accuracy check."},
    "qwen_translation": {"model": QWEN_ID, "model_revision": qwen_revision,
                         "text": qwen_candidate, "chunks": qwen_chunks} if use_fallback else None,
    "selected_translation": {"provider": "qwen" if use_fallback else "whisper",
                             "text": final_candidate},
    "timings": {"whisper_total_seconds": round(whisper_seconds, 3),
                "qwen_load_seconds": round(qwen_load_seconds, 3),
                "qwen_check_and_translation_seconds": round(qwen_seconds, 3)},
    "gpu_memory": {"whisper_observed_peak_mib": whisper_peak_mb,
                   "qwen_observed_peak_mib": qwen_peak_mb,
                   "note": "1-second nvidia-smi sampling; brief peaks may be missed."},
    "runtime": {"gpu": torch.cuda.get_device_name(0), "whisper_model": "large-v3",
                "qwen_model": QWEN_ID, "whisper_compute": "float16",
                "qwen_compute": "float16", "model_loading": "sequential",
                "versions": {package: importlib.metadata.version(package)
                             for package in ("faster-whisper", "transformers", "torch")}},
}
json_path = directory / (stem + ".pipeline.json")
original_path = directory / (stem + ".original.txt")
whisper_path_text = directory / (stem + ".whisper-english.txt")
selected_path = directory / (stem + ".selected-english.txt")
json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
original_path.write_text(original, encoding="utf-8")
whisper_path_text.write_text(whisper_english, encoding="utf-8")
selected_path.write_text(final_candidate, encoding="utf-8")
result_paths = (json_path, original_path, whisper_path_text, selected_path)
for path in result_paths:
    files.download(str(path))
print("If the browser blocks multiple downloads, use the Colab Files panel:", directory)
""")

    notebook = {"nbformat": 4, "nbformat_minor": 5, "cells": cells,
                "metadata": {"accelerator": "GPU",
                             "colab": {"name": "PulsePak Whisper + Qwen conditional pipeline"},
                             "kernelspec": {"display_name": "Python 3", "language": "python",
                                            "name": "python3"}}}
    output = ROOT / "notebooks" / "pipeline_colab.ipynb"
    output.write_text(json.dumps(notebook, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(output)


if __name__ == "__main__":
    build()
