"""Process exactly one user-selected bundle. No polling, server, or tunnel."""

import hashlib
import json
import tempfile
import zipfile
from pathlib import Path
from uuid import UUID, uuid4

from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings

MAX_BYTES = 25_000_000
MAX_SECONDS = 120
EXTENSIONS = {".wav", ".mp3", ".mp4", ".mpeg", ".mpga", ".m4a", ".webm", ".ogg", ".flac"}


def process_bundle(bundle: Path, output_dir: Path, engine=None, *, both=False, translation_prompt=None) -> Path:
    with zipfile.ZipFile(bundle) as archive:
        if len(archive.infolist()) != 2 or archive.getinfo("job.json").file_size > 16384:
            raise ValueError("Expected one audio file and one small job.json manifest.")
        manifest = json.loads(archive.read("job.json"))
        job_id = manifest["job_id"]
        if str(UUID(job_id)) != job_id or manifest.get("schema_version") != 1:
            raise ValueError("Unsupported job manifest.")
        name = manifest["audio_file"]
        if name != "audio" + Path(name).suffix or Path(name).suffix not in EXTENSIONS:
            raise ValueError("Invalid recording name.")
        if set(archive.namelist()) != {"job.json", name}:
            raise ValueError("Unexpected files in job bundle.")
        if not 0 < archive.getinfo(name).file_size <= MAX_BYTES:
            raise ValueError("Recording exceeds the 25 MB limit.")
        if manifest.get("language") not in {None, "ur", "pa", "en"}:
            raise ValueError("Unsupported language hint.")
        audio = archive.read(name)
    digest = hashlib.sha256(audio).hexdigest()
    if digest != manifest["audio_sha256"]:
        raise ValueError("Recording checksum mismatch. Download the job again.")
    if engine is None:
        engine = WhisperEngine(Settings(token="not-a-network-service-" + "x" * 32,
                                       max_audio_seconds=MAX_SECONDS, model_path="large-v3",
                                       task="translate", compute_type="float16",
                                       original_audio_input=True, temperature=None))
    with tempfile.TemporaryDirectory(prefix="pulsepak-") as directory:
        path = Path(directory) / name
        path.write_bytes(audio)
        transcription = None
        prompted_translation = None
        if both:
            # Two passes on the same model instance; weights load only once.
            transcription = engine.transcribe(path, manifest["language"], task="transcribe")
            transcription["provider"] = "manual_colab"
            result = engine.transcribe(path, manifest["language"], task="translate")
            if translation_prompt:
                prompted_translation = engine.transcribe(
                    path, manifest["language"], task="translate", initial_prompt=translation_prompt)
                prompted_translation["provider"] = "manual_colab"
        else:
            result = engine.transcribe(path, manifest["language"])
    result["provider"] = "manual_colab"
    envelope = {"schema_version": 1, "job_id": job_id, "audio_sha256": digest, "result": result}
    if both:
        envelope["transcription"] = transcription
        envelope["translation"] = result
        # Keep result as the English translation for the existing job importer.
    if prompted_translation is not None:
        envelope["prompted_translation"] = prompted_translation
        envelope["prompt_experiment"] = {"initial_prompt": translation_prompt, "status": "needs_review",
            "note": "Whisper reprocesses audio; initial_prompt is decoder context, not a text-only translator."}
    output_dir.mkdir(parents=True, exist_ok=True)
    output = output_dir / f"{job_id}.result.json"
    output.write_text(json.dumps(envelope, ensure_ascii=False, indent=2), encoding="utf-8")
    return output


def process_recording(recording: Path, output_dir: Path, language=None, engine=None, *, both=False, translation_prompt=None) -> Path:
    """Use the same processing contract without requiring the application yet."""
    if recording.suffix.lower() not in EXTENSIONS:
        raise ValueError("Choose a supported audio recording.")
    if not 0 < recording.stat().st_size <= MAX_BYTES:
        raise ValueError("Choose a non-empty recording no larger than 25 MB.")
    if language not in {None, "ur", "pa", "en"}:
        raise ValueError("Language must be auto, Urdu, Punjabi, or English.")
    audio = recording.read_bytes()
    name = "audio" + recording.suffix.lower()
    manifest = {"schema_version": 1, "job_id": str(uuid4()), "audio_file": name,
                "audio_sha256": hashlib.sha256(audio).hexdigest(), "language": language}
    with tempfile.TemporaryDirectory(prefix="pulsepak-input-") as directory:
        bundle = Path(directory) / "job.zip"
        with zipfile.ZipFile(bundle, "w") as archive:
            archive.writestr("job.json", json.dumps(manifest))
            archive.writestr(name, audio)
        return process_bundle(bundle, output_dir, engine, both=both, translation_prompt=translation_prompt)
