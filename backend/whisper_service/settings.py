"""Read explicit deployment settings; do not start inference on import."""

import os
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    token: str = field(repr=False)
    device: str = "cuda"
    compute_type: str = "float16"
    model_path: str = "large-v3-turbo"
    task: str = "transcribe"
    original_audio_input: bool = False
    temperature: float | None = 0.0
    max_upload_bytes: int = 25 * 1024 * 1024
    max_audio_seconds: int = 120
    temp_root: Path | None = None

    def __post_init__(self):
        if len(self.token) < 32 or not self.token.isascii():
            raise ValueError("WHISPER_API_TOKEN must contain at least 32 ASCII characters.")
        if self.task not in {"transcribe", "translate"}:
            raise ValueError("Whisper task must be transcribe or translate.")
        if self.task == "translate" and "turbo" in self.model_path.lower():
            raise ValueError("Use a multilingual non-turbo model such as large-v3 for translation.")
        if self.device not in {"cuda", "cpu"}:
            raise ValueError("WHISPER_DEVICE must be cuda or cpu.")
        if self.max_upload_bytes <= 0 or self.max_audio_seconds <= 0:
            raise ValueError("Audio limits must be positive.")

    @classmethod
    def from_env(cls):
        device = os.getenv("WHISPER_DEVICE", "cuda")
        return cls(
            token=os.getenv("WHISPER_API_TOKEN", ""),
            device=device,
            compute_type=os.getenv("WHISPER_COMPUTE_TYPE", "int8" if device == "cpu" else "float16"),
            model_path=os.getenv("WHISPER_MODEL_PATH", "large-v3-turbo"),
            max_upload_bytes=int(os.getenv("WHISPER_MAX_UPLOAD_BYTES", str(25 * 1024 * 1024))),
            max_audio_seconds=int(os.getenv("WHISPER_MAX_AUDIO_SECONDS", "120")),
        )
