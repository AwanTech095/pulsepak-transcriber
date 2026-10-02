import json
import sys
from pathlib import Path
from types import SimpleNamespace

from colab_worker import process_recording
from test_service import TOKEN, wav_bytes
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


def test_colab_baseline_uses_original_audio_float16_and_default_temperature(tmp_path, monkeypatch):
    loads, calls = [], []

    class Model:
        def __init__(self, name, **kwargs):
            loads.append((name, kwargs))

        def transcribe(self, audio, **kwargs):
            assert isinstance(audio, str)
            assert Path(audio).read_bytes() == wav_bytes()
            assert kwargs == {"language": "pa", "task": kwargs["task"], "beam_size": 5, "vad_filter": True}
            calls.append(kwargs["task"])
            text = "original" if kwargs["task"] == "transcribe" else "English translation"
            return iter([SimpleNamespace(start=0, end=.1, text=text)]), SimpleNamespace(language="pa")

    monkeypatch.setitem(sys.modules, "faster_whisper", SimpleNamespace(WhisperModel=Model))
    engine = WhisperEngine(Settings(token=TOKEN, model_path="large-v3", task="translate",
                                    compute_type="float16", original_audio_input=True, temperature=None))
    audio = tmp_path / "clip.wav"
    audio.write_bytes(wav_bytes())
    output = process_recording(audio, tmp_path / "results", "pa", engine, both=True)
    assert loads == [("large-v3", {"device": "cuda", "compute_type": "float16", "num_workers": 1})]
    assert calls == ["transcribe", "translate"]
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["translation"]["runtime"]["temperature"] == "library_default"
    assert result["translation"]["runtime"]["audio_input"] == "original_file"
    assert result["transcription"]["text"] == "original"
    assert result["translation"]["text"] == "English translation"
