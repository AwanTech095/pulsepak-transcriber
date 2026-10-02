import json
import sys
from types import SimpleNamespace

import pytest

from colab_worker import process_recording
from test_service import TOKEN, wav_bytes
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


def test_two_passes_load_one_model_and_preserve_separate_results(tmp_path, monkeypatch):
    loads, calls = [], []

    class Model:
        def __init__(self, name, **kwargs):
            loads.append(name)

        def transcribe(self, audio, **kwargs):
            calls.append((kwargs["task"], kwargs["language"]))
            text = "السلام علیکم" if kwargs["task"] == "transcribe" else "Peace be upon you"
            return iter([SimpleNamespace(start=0, end=.1, text=text)]), SimpleNamespace(language="ur")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Model))
    engine = WhisperEngine(Settings(token=TOKEN, model_path="large-v3", task="translate"))
    path = tmp_path / "audio.wav"
    path.write_bytes(wav_bytes())
    output = process_recording(path, tmp_path / "results", "ur", engine, both=True)
    combined = json.loads(output.read_text(encoding="utf-8"))
    assert loads == ["large-v3"]
    assert calls == [("transcribe", "ur"), ("translate", "ur")]
    original, english = combined["transcription"], combined["translation"]
    assert original["text"] == "السلام علیکم" and original["language"] == "ur"
    assert english["text"] == "Peace be upon you" and english["language"] == "en"
    assert original["runtime"]["model_loaded_this_request"] is True
    assert english["runtime"]["model_loaded_this_request"] is False
    assert original["segments"] != english["segments"]
    assert combined["result"] == english


def test_failed_second_pass_does_not_export_completed_pair(tmp_path):
    class FailingModel:
        def transcribe(self, path, language, *, task):
            if task == "translate":
                raise RuntimeError("translation failed")
            return {"text": "original"}

    path = tmp_path / "audio.wav"
    path.write_bytes(wav_bytes())
    with pytest.raises(RuntimeError, match="translation failed"):
        process_recording(path, tmp_path / "results", engine=FailingModel(), both=True)
    assert not (tmp_path / "results").exists()
