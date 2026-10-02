import ast
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

from colab_worker import process_bundle, process_recording
from test_service import wav_bytes

ROOT = Path(__file__).resolve().parents[2]


class StubWhisper:
    def __init__(self):
        self.languages = []

    def transcribe(self, path, language, *, task="translate", initial_prompt=None):
        assert path.read_bytes() == wav_bytes()
        self.languages.append(language)
        return {"model": "whisper-large-v3", "text": "السلام علیکم" if task == "transcribe" else "Peace be upon you",
                "language": "ur" if task == "transcribe" else "en", "source_language": "ur", "task": task, "audio_seconds": .1, "segments": [], "timings": {}, "runtime": {}}


def test_direct_recording_uses_same_envelope(tmp_path):
    audio = tmp_path / "Punjabi.WAV"
    audio.write_bytes(wav_bytes())
    engine = StubWhisper()
    path = process_recording(audio, tmp_path / "results", "pa", engine)
    result = json.loads(path.read_text(encoding="utf-8"))
    assert result["schema_version"] == 1
    assert result["result"]["provider"] == "manual_colab"
    assert result["result"]["text"] == "Peace be upon you"
    assert engine.languages == ["pa"]
    with pytest.raises(ValueError, match="Language"):
        process_recording(audio, tmp_path, "invalid", engine)
    audio.write_bytes(b"")
    with pytest.raises(ValueError, match="non-empty"):
        process_recording(audio, tmp_path, engine=engine)


def test_notebook_embeds_current_sources_and_runs_manual_cells(tmp_path, monkeypatch):
    notebook = json.loads((ROOT / "notebooks/manual_colab.ipynb").read_text(encoding="utf-8"))
    cells = ["".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"]
    for code in cells:
        compile(code, "notebook-cell", "exec")
    for node in ast.parse(cells[1]).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "SOURCES" for t in node.targets):
            sources = ast.literal_eval(node.value)
            break
    for name, code in sources.items():
        assert code == (ROOT / "backend" / name).read_text(encoding="utf-8")
        compile(code, name, "exec")

    downloads = []
    files = SimpleNamespace(upload=lambda: {"clip.wav": wav_bytes()}, download=downloads.append)
    google = ModuleType("google")
    colab = ModuleType("google.colab")
    colab.files = files
    google.colab = colab
    monkeypatch.setitem(sys.modules, "google", google)
    monkeypatch.setitem(sys.modules, "google.colab", colab)

    def local_path(value):
        return tmp_path / value.removeprefix("/content/") if value.startswith("/content/") else Path(value)

    engine = StubWhisper()
    scope = {"Path": local_path, "engine": engine, "process_bundle": process_bundle,
             "process_recording": process_recording, "input_path": None, "result_path": None}
    for code in cells[2:]:
        exec(code, scope)
    assert engine.languages == ["pa", "pa", "pa"]
    assert len(downloads) == 4
    assert Path(downloads[1]).read_text(encoding="utf-8") == "السلام علیکم"
    assert Path(downloads[2]).read_text(encoding="utf-8") == "Peace be upon you"
    combined = json.loads(Path(downloads[0]).read_text(encoding="utf-8"))
    assert combined["transcription"]["task"] == "transcribe"
    assert combined["translation"]["task"] == "translate"
    # Selecting another file clears the previous result even if upload fails.
    files.upload = lambda: {"wrong.exe": b"bad"}
    with pytest.raises(ValueError, match="supported audio"):
        exec(cells[2], scope)
    with pytest.raises(ValueError, match="successfully"):
        exec(cells[4], scope)
    assert len(downloads) == 4
