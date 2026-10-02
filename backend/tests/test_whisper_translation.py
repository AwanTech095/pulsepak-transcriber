from types import SimpleNamespace

import pytest

from test_service import TOKEN, wav_bytes
from whisper_service.engine import WhisperEngine
from whisper_service.settings import Settings


@pytest.mark.parametrize("hint,detected", [("ur", "ur"), ("pa", "pa"), (None, "ur"), ("en", "en")])
def test_translation_preserves_input_hint_and_labels_english_output(tmp_path, hint, detected):
    path = tmp_path / "audio.wav"
    path.write_bytes(wav_bytes())
    settings = Settings(token=TOKEN, model_path="large-v3", task="translate", compute_type="int8_float16")
    engine = WhisperEngine(settings)

    def translate(audio, **kwargs):
        assert kwargs["task"] == "translate"
        assert kwargs["language"] == hint
        return iter([SimpleNamespace(start=0, end=.1, text=" I have a headache. ")]), SimpleNamespace(language=detected)

    engine.model = SimpleNamespace(transcribe=translate)
    result = engine.transcribe(path, hint)
    assert result["text"] == "I have a headache."
    assert result["language"] == "en"
    assert result["source_language"] == detected
    assert result["task"] == "translate"
    assert result["model"] == "whisper-large-v3"
    assert result["segments"][0]["text"] == result["text"]


def test_turbo_cannot_be_accidentally_selected_for_translation():
    with pytest.raises(ValueError, match="non-turbo"):
        Settings(token=TOKEN, task="translate")
    with pytest.raises(ValueError, match="task"):
        Settings(token=TOKEN, task="unsupported")
