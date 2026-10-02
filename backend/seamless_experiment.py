"""Manual SeamlessM4T v2 speech-to-text experiment; no app or network service."""

import hashlib
import json
import tempfile
import zipfile
from pathlib import Path
from time import perf_counter
from uuid import UUID, uuid4

import av
import numpy as np

MODEL_ID = "facebook/seamless-m4t-v2-large"
MAX_BYTES = 25_000_000
MAX_SECONDS = 3600
CHUNK_SECONDS = 20
EXTENSIONS = {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac"}
LANGUAGES = {"pa": "pan", "ur": "urd", "en": "eng"}


def decode_audio(path, max_seconds=MAX_SECONDS):
    """Decode bounded audio into a 16 kHz mono float32 waveform."""
    pieces = []
    count = 0
    try:
        with av.open(str(path)) as container:
            if not container.streams.audio:
                raise ValueError("The file has no audio track.")
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in container.decode(container.streams.audio[0]):
                frame.pts = None
                for converted in resampler.resample(frame):
                    samples = converted.to_ndarray().reshape(-1)
                    count += len(samples)
                    if count > max_seconds * 16000:
                        raise ValueError(f"Audio exceeds the {max_seconds}-second experiment limit.")
                    pieces.append(samples)
            for converted in resampler.resample(None):
                samples = converted.to_ndarray().reshape(-1)
                count += len(samples)
                if count > max_seconds * 16000:
                    raise ValueError(f"Audio exceeds the {max_seconds}-second experiment limit.")
                pieces.append(samples)
    except av.error.FFmpegError as exc:
        raise ValueError("The recording could not be decoded.") from exc
    if not count:
        raise ValueError("The file contains no decoded audio.")
    return np.concatenate(pieces).astype(np.float32) / 32768.0


def chunks(audio, seconds=CHUNK_SECONDS):
    """Yield consecutive windows with full coverage; bounds are not word timestamps."""
    if not 0 < seconds <= 30 or len(audio) == 0:
        raise ValueError("Use nonempty audio and a chunk length of at most 30 seconds.")
    step = int(seconds * 16000)
    for start in range(0, len(audio), step):
        end = min(start + step, len(audio))
        yield start / 16000, end / 16000, audio[start:end]


def read_input(path, language):
    """Return recording metadata and a local path for a direct file or app job ZIP."""
    path = Path(path)
    if path.suffix.lower() == ".zip":
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
            if len(names) != 2 or "job.json" not in names or archive.getinfo("job.json").file_size > 16384:
                raise ValueError("Expected one audio file and one small job.json manifest.")
            manifest = json.loads(archive.read("job.json"))
            job_id = manifest["job_id"]
            if str(UUID(job_id)) != job_id or manifest.get("schema_version") != 1:
                raise ValueError("Unsupported job manifest.")
            name = manifest["audio_file"]
            if name != "audio" + Path(name).suffix or Path(name).suffix.lower() not in EXTENSIONS or set(names) != {"job.json", name}:
                raise ValueError("Unexpected recording in job ZIP.")
            if not 0 < archive.getinfo(name).file_size <= MAX_BYTES:
                raise ValueError("Recording exceeds the 25 MB limit.")
            data = archive.read(name)
            if hashlib.sha256(data).hexdigest() != manifest["audio_sha256"]:
                raise ValueError("Recording checksum mismatch.")
            language = manifest.get("language")
    else:
        if path.suffix.lower() not in EXTENSIONS or not 0 < path.stat().st_size <= MAX_BYTES:
            raise ValueError("Choose supported, nonempty audio up to 25 MB.")
        data = path.read_bytes()
        name = "audio" + path.suffix.lower()
        job_id = str(uuid4())
    if language not in LANGUAGES:
        raise ValueError("Choose pa, ur, or en. An app ZIP with auto language needs an explicit language in its manifest.")
    return {"job_id": job_id, "audio_sha256": hashlib.sha256(data).hexdigest(),
            "source_file": path.name, "language": language, "audio_name": name, "audio": data}


def infer(audio, source_language, processor, model, torch):
    """Run source-language ASR and direct English speech translation on each window."""
    if source_language not in LANGUAGES:
        raise ValueError("Choose pa, ur, or en.")
    source_code = LANGUAGES[source_language]
    passes = {"transcription": [], "translation": []}
    timings = {"transcription": 0.0, "translation": 0.0}
    for start, end, waveform in chunks(audio):
        inputs = processor(audio=waveform, sampling_rate=16000, return_tensors="pt")
        inputs = {key: value.to(device=model.device, dtype=model.dtype) if value.is_floating_point()
                  else value.to(model.device) for key, value in inputs.items()}
        for task, target in (("transcription", source_code), ("translation", "eng")):
            begun = perf_counter()
            with torch.inference_mode():
                tokens = model.generate(**inputs, tgt_lang=target, max_new_tokens=256)
            text = processor.batch_decode(tokens, skip_special_tokens=True)[0].strip()
            timings[task] += perf_counter() - begun
            passes[task].append({"start": start, "end": end, "text": text})
    duration = len(audio) / 16000
    result = {}
    for task, target in (("transcription", source_code), ("translation", "eng")):
        result[task] = {"provider": "manual_seamless_colab", "model": MODEL_ID,
                        "task": "transcribe" if task == "transcription" else "translate",
                        "source_language": source_language, "language": target,
                        "text": " ".join(item["text"] for item in passes[task] if item["text"]).strip(),
                        "segments": passes[task], "audio_seconds": duration,
                        "timings": {"inference_seconds": round(timings[task], 3),
                                    "processing_to_audio_ratio": round(timings[task] / duration, 4)},
                        "runtime": {"device": str(model.device), "chunk_seconds": CHUNK_SECONDS,
                                    "segment_bounds": "audio windows, not word or utterance timestamps",
                                    "translation_control": "tgt_lang; no text prompt"}}
    return result


def process(path, output_dir, language, processor, model, torch):
    info = read_input(path, language)
    with tempfile.TemporaryDirectory(prefix="pulsepak-seamless-") as directory:
        audio_path = Path(directory) / info["audio_name"]
        audio_path.write_bytes(info["audio"])
        audio = decode_audio(audio_path)
    result = infer(audio, info["language"], processor, model, torch)
    envelope = {"schema_version": 1, "job_id": info["job_id"],
                "audio_sha256": info["audio_sha256"], "source_file": info["source_file"],
                "status": "needs_review", **result}
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{info['job_id']}.seamless.result.json"
    output.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
    return output
