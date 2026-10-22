import httpx
import pytest

from check_openai_transcription import MODEL, PROMPT_PATH, transcribe_once


def test_unprompted_request_omits_prompt_and_language_entirely(tmp_path):
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"fixture")
    calls = []
    def handler(request):
        calls.append(request)
        body = request.read()
        assert MODEL.encode() in body
        for name in ("prompt", "language", "chunking_strategy"):
            assert f'name="{name}"'.encode() not in body
        return httpx.Response(200, json={"text": "English and اردو"})
    document, metadata = transcribe_once(audio, "fake-key", transport=httpx.MockTransport(handler))
    assert document["text"] == "English and اردو"
    assert metadata["prompt_enabled"] is False
    assert metadata["prompt_sha256"] is None
    assert len(calls) == 1


def test_prompted_request_preserves_unicode_without_diarization_fields(tmp_path):
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"fixture-audio")
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()
    expected = {"text": "مینوں درد اے and English", "usage": {"total_tokens": 10}}
    calls = []
    def handler(request):
        calls.append(request)
        body = request.read()
        assert MODEL.encode() in body
        assert b'name="response_format"\r\n\r\njson\r\n' in body
        assert prompt.encode("utf-8") in body
        for name in ("chunking_strategy", "language", "timestamp_granularities", "known_speaker_names"):
            assert f'name="{name}"'.encode() not in body
        return httpx.Response(200, json=expected)
    document, metadata = transcribe_once(audio, "fake-key", prompt,
        transport=httpx.MockTransport(handler))
    assert document == expected
    assert metadata["model"] == MODEL
    assert metadata["usage"] == expected["usage"]
    assert metadata["prompt_enabled"] is True
    assert len(metadata["prompt_sha256"]) == 64
    assert len(calls) == 1


def test_prompted_error_is_redacted_and_never_retried(tmp_path):
    audio = tmp_path / "clip.wav"
    audio.write_bytes(b"fixture")
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(400, json={"error": {"message": "Bad audio fake-key sk-secret"}})
    with pytest.raises(RuntimeError) as error:
        transcribe_once(audio, "fake-key", "fixture prompt", transport=httpx.MockTransport(handler))
    assert "Bad audio" in str(error.value)
    assert "fake-key" not in str(error.value) and "sk-secret" not in str(error.value)
    assert len(calls) == 1
