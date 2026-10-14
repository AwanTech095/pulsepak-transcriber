"""Benchmark cold/warm local Whisper inference without an API key or server."""

import argparse
import importlib.metadata
import json
import platform
import subprocess
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from gpu_probe import GpuMemoryProbe
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("audio", type=Path)
    parser.add_argument("--model", choices=["large-v3-turbo", "large-v3"], default="large-v3-turbo")
    parser.add_argument("--language", choices=["ur", "pa", "en", "auto"], default="ur")
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--translate", action="store_true", help="Additional audio-to-English pass; requires large-v3")
    parser.add_argument("--multilingual", action="store_true",
                        help="Detect language for every decoding segment (code-switching experiment)")
    parser.add_argument("--output-dir", type=Path, default=Path("outputs/whisper-benchmarks"))
    args = parser.parse_args()
    if args.runs < 1 or not args.audio.is_file() or not 0 < args.audio.stat().st_size <= 25_000_000:
        parser.error("Choose a nonempty audio file up to 25 MB and at least one run.")
    if args.translate and args.model == "large-v3-turbo":
        parser.error("Use --model large-v3 for the direct translation comparison.")
    if args.multilingual and args.language != "auto":
        parser.error("Use --language auto with --multilingual for the code-switching comparison.")
    engine = WhisperEngine(Settings(token="local-benchmark-" + "x" * 32,
        model_path=args.model, max_audio_seconds=3600,
        original_audio_input=True, temperature=None))
    hardware = subprocess.check_output(["nvidia-smi", "--query-gpu=index,name,memory.total,driver_version",
        "--format=csv"], text=True, timeout=10)
    directory = args.output_dir / uuid4().hex
    directory.mkdir(parents=True)
    for index in range(args.runs):
        probe = GpuMemoryProbe().start()
        started = perf_counter()
        try:
            result = engine.transcribe(args.audio, None if args.language == "auto" else args.language,
                                       multilingual=args.multilingual)
            translation = engine.transcribe(args.audio, None if args.language == "auto" else args.language,
                                           task="translate") if args.translate else None
        finally:
            peak = probe.stop()
        report = {"status": "needs_review", "run": index + 1,
                  "input_filename": args.audio.name, "language_hint": args.language,
                  "transcription": result, "translation": translation,
                  "total_seconds": round(perf_counter() - started, 3),
                  "observed_gpu0_peak_mib": peak,
                  "memory_note": "Device-wide GPU 0 memory sampled every second; includes other processes and may miss peaks.",
                  "hardware": hardware, "platform": platform.platform(),
                  "versions": {name: importlib.metadata.version(name) for name in ("faster-whisper", "ctranslate2", "av")}}
        (directory / f"run-{index + 1}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
        (directory / f"run-{index + 1}.txt").write_text(result["text"], encoding="utf-8")
        print(f"Run {index + 1}: {report['total_seconds']} s; sampled GPU 0 peak {peak} MiB")
    print(f"Saved results: {directory.resolve()}")


if __name__ == "__main__":
    main()
