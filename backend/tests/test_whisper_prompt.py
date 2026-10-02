import json
from types import SimpleNamespace

from colab_worker import process_recording
from test_service import TOKEN, wav_bytes
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


def test_prompt_only_reaches_experimental_pass_and_results_stay_separate(tmp_path):
    calls = []
    def transcribe(audio, **kwargs):
        calls.append(kwargs)
        text = "original" if kwargs["task"] == "transcribe" else ("prompted" if "initial_prompt" in kwargs else "baseline")
        return iter([SimpleNamespace(start=0, end=.1, text=text)]), SimpleNamespace(language="pa")
    engine = WhisperEngine(Settings(token=TOKEN, model_path="large-v3", task="translate", temperature=None))
    engine.model = SimpleNamespace(transcribe=transcribe)
    audio = tmp_path / "clip.wav"
    audio.write_bytes(wav_bytes())
    output = process_recording(audio, tmp_path / "results", "pa", engine, both=True,
                               translation_prompt="Translate meaning into English.")
    result = json.loads(output.read_text(encoding="utf-8"))
    assert len(calls) == 3
    assert "initial_prompt" not in calls[0] and "initial_prompt" not in calls[1]
    assert calls[2]["initial_prompt"] == "Translate meaning into English."
    assert all(call["language"] == "pa" and "temperature" not in call for call in calls)
    assert result["transcription"]["text"] == "original"
    assert result["translation"]["text"] == "baseline"
    assert result["prompted_translation"]["text"] == "prompted"
    assert result["result"] == result["translation"]
    assert result["prompt_experiment"]["status"] == "needs_review"
