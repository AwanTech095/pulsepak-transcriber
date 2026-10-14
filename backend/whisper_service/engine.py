"""Bounded audio decoding and lazy GPU inference, independent of the host."""

from pathlib import Path
from time import perf_counter

import av
import numpy as np

from .settings import Settings


class InvalidAudio(ValueError):
    pass


class AudioTooLong(ValueError):
    pass


def decode_audio(path: Path, max_seconds: int) -> np.ndarray:
    """Decode to mono 16 kHz, stopping before an oversized decoded clip is retained."""
    chunks = []
    sample_count = 0
    limit = max_seconds * 16000

    def append(frame):
        nonlocal sample_count
        samples = frame.to_ndarray().reshape(-1)
        sample_count += len(samples)
        if sample_count > limit:
            raise AudioTooLong(f"Audio exceeds the {max_seconds}-second experiment limit.")
        chunks.append(samples)

    try:
        with av.open(str(path)) as container:
            if not container.streams.audio:
                raise InvalidAudio("The file has no audio track.")
            stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="s16", layout="mono", rate=16000)
            for frame in container.decode(stream):
                frame.pts = None
                for converted in resampler.resample(frame):
                    append(converted)
            for converted in resampler.resample(None):
                append(converted)
    except av.error.FFmpegError as exc:
        raise InvalidAudio("The recording could not be decoded.") from exc
    if not sample_count:
        raise InvalidAudio("The file contains no decoded audio.")
    return np.concatenate(chunks).astype(np.float32) / 32768.0


class WhisperEngine:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.model = None

    @property
    def loaded(self):
        return self.model is not None

    def transcribe(self, path: Path, language: str | None, *, task: str | None = None,
                   initial_prompt: str | None = None, multilingual: bool = False) -> dict:
        task = self.settings.task if task is None else task
        if task not in {"transcribe", "translate"}:
            raise ValueError("Task must be transcribe or translate.")
        if task == "translate" and "turbo" in self.settings.model_path.lower():
            raise ValueError("Use a non-turbo multilingual model for translation.")
        audio = decode_audio(path, self.settings.max_audio_seconds)
        load_seconds = 0.0
        loaded_this_request = not self.loaded
        if loaded_this_request:
            from faster_whisper import WhisperModel

            started = perf_counter()
            # CUDA failures remain errors: never silently fall back to CPU.
            self.model = WhisperModel(
                self.settings.model_path,
                device=self.settings.device,
                compute_type=self.settings.compute_type,
                num_workers=1,
            )
            load_seconds = perf_counter() - started

        started = perf_counter()
        # Validate duration above, but let faster-whisper decode the unchanged file
        # when reproducing the notebook baseline. Do not pass our resampled array.
        options = {} if self.settings.temperature is None else {"temperature": self.settings.temperature}
        if initial_prompt is not None:
            if not isinstance(initial_prompt, str) or len(initial_prompt) > 1000:
                raise ValueError("Use a short text prompt of at most 1000 characters.")
            options["initial_prompt"] = initial_prompt
        generated, info = self.model.transcribe(
            str(path) if self.settings.original_audio_input else audio,
            language=language,
            task=task,
            beam_size=5,
            vad_filter=True,
            multilingual=multilingual,
            **options,
        )
        # faster-whisper executes transcription while this generator is consumed.
        segments = [
            {"start": s.start, "end": s.end, "text": s.text.strip()}
            for s in generated
        ]
        seconds = perf_counter() - started
        duration = len(audio) / 16000
        return {
            "provider": "self_hosted_whisper",
            "model": "whisper-large-v3" if self.settings.model_path == "large-v3" else "whisper-large-v3-turbo",
            "task": task,
            "source_language": info.language,
            "language": "en" if task == "translate" else info.language,
            "text": " ".join(s["text"] for s in segments).strip(),
            "segments": segments,
            "audio_seconds": duration,
            "timings": {
                "model_load_seconds": round(load_seconds, 3),
                "transcription_seconds": round(seconds, 3),
                "processing_to_audio_ratio": round(seconds / duration, 4),
            },
            "runtime": {
                "device": self.settings.device,
                "compute_type": self.settings.compute_type,
                "audio_input": "original_file" if self.settings.original_audio_input else "decoded_array",
                "temperature": "library_default" if self.settings.temperature is None else self.settings.temperature,
                "model_loaded_this_request": loaded_this_request,
                "initial_prompt": initial_prompt,
                "multilingual": multilingual,
            },
        }
