import json
import time
from uuid import uuid4

import httpx
import numpy as np
import pytest
import wave
from fastapi.testclient import TestClient

from main_app.app import create_app
from main_app.gemini import GeminiTranscriber, ProviderError, normalize_output
from test_service import wav_bytes


def test_gemini_inline_request_and_normalized_result(tmp_path):
    requests = []

    def handler(request):
        requests.append(request)
        assert request.url.path == "/v1beta/interactions"
        body = json.loads(request.content)
        assert body["model"] == "gemini-3.8-flash"
        assert body["input"][1]["type"] == "audio"
        assert body["response_format"]["mime_type"] == "application/json"
        return httpx.Response(200, json={"output_text": json.dumps({
            "original_transcript": "اصل متن", "english_translation": "Original text"})})

    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    result = GeminiTranscriber("test-key", httpx.MockTransport(handler)).transcribe(path, "ur", 0.1)
    assert result["original_text"] == "اصل متن"
    assert result["english_text"] == "Original text"
    assert result["segments"] == []
    assert len(requests) == 1
    assert normalize_output({"steps": [{"type": "model_output", "content": [{"type": "text", "text": json.dumps({"original_transcript": "a", "english_translation": "b"})}]}]}, 1)["original_text"] == "a"


def test_gemini_file_upload_and_cleanup(tmp_path, monkeypatch):
    import main_app.gemini as gemini
    monkeypatch.setattr(gemini, "INLINE_LIMIT", 1)
    paths = []

    def handler(request):
        paths.append((request.method, request.url.path))
        if request.url.path == "/upload/v1beta/files":
            return httpx.Response(200, headers={"x-goog-upload-url":
                                              "https://generativelanguage.googleapis.com/upload/session"})
        if request.url.path == "/upload/session":
            return httpx.Response(200, json={"file": {"name": "files/test", "uri":
                "https://generativelanguage.googleapis.com/v1beta/files/test", "state": "ACTIVE"}})
        if request.url.path == "/v1beta/interactions":
            body = json.loads(request.content)
            assert body["input"][1]["uri"].endswith("files/test")
            return httpx.Response(200, json={"output_text": json.dumps({
                "original_transcript": "a", "english_translation": "b"})})
        if request.url.path == "/v1beta/files/test" and request.method == "DELETE":
            return httpx.Response(200)
        raise AssertionError(request.url)

    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    result = GeminiTranscriber("test-key", httpx.MockTransport(handler)).transcribe(path, "ur", .1)
    assert result["english_text"] == "b"
    assert paths[-1] == ("DELETE", "/v1beta/files/test")


def test_gemini_unexpected_http_error_reports_status_without_response_body(tmp_path, monkeypatch):
    import main_app.gemini as gemini
    monkeypatch.setattr(gemini, "sleep", lambda seconds: None)
    def handler(request):
        return httpx.Response(503, json={"error": {"status": "UNAVAILABLE", "message": "private response detail"}})

    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    with pytest.raises(ProviderError, match=r"HTTP 503 after 9 attempts") as caught:
        GeminiTranscriber("test-key", httpx.MockTransport(handler)).transcribe(path, "ur", 0.1)
    assert "private response detail" not in str(caught.value)


@pytest.mark.parametrize("temporary_status", [429, 503])
def test_gemini_uses_fallback_after_transient_busy_response(tmp_path, monkeypatch, temporary_status):
    import main_app.gemini as gemini
    monkeypatch.setattr(gemini, "sleep", lambda seconds: None)
    requested = []

    def handler(request):
        model = json.loads(request.content)["model"]
        requested.append(model)
        if model == "gemini-3.8-flash":
            return httpx.Response(temporary_status, json={"error": {"status": "UNAVAILABLE"}})
        return httpx.Response(200, json={"output_text": json.dumps({
            "original_transcript": "hello", "english_translation": "hello"})})

    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    result = GeminiTranscriber("test-key", httpx.MockTransport(handler)).transcribe(path, "ur", .1)
    assert requested == ["gemini-3.8-flash"] * 3 + ["gemini-3.7-flash"]
    assert result["model"] == "gemini-3.7-flash"
    assert result["attempts"] == 4


def test_gemini_does_not_fallback_on_invalid_request(tmp_path):
    requested = []

    def handler(request):
        requested.append(json.loads(request.content)["model"])
        return httpx.Response(400, json={"error": {"status": "INVALID_ARGUMENT"}})

    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    with pytest.raises(ProviderError, match="rejected the recording"):
        GeminiTranscriber("test-key", httpx.MockTransport(handler)).transcribe(path, "ur", .1)
    assert requested == ["gemini-3.8-flash"]


def test_mp4_audio_is_converted_to_supported_wav(tmp_path, monkeypatch):
    import main_app.gemini as gemini

    source = tmp_path / "clip.mp4"
    source.write_bytes(b"container")
    monkeypatch.setattr(gemini, "decode_audio", lambda path, limit: np.zeros(1600, dtype=np.float32))
    transcriber = GeminiTranscriber("test-key")
    converted = []

    def inspect_audio(path, language, duration):
        with wave.open(str(path), "rb") as audio:
            converted.append((audio.getnchannels(), audio.getframerate(), audio.getnframes()))
        return {"ok": True}

    monkeypatch.setattr(transcriber, "_transcribe_audio", inspect_audio)
    assert transcriber.transcribe(source, "ur", .1) == {"ok": True}
    assert converted == [(1, 16000, 1600)]


class StubProvider:
    api_key = "test-key"

    def transcribe(self, path, language, duration):
        assert path.read_bytes() == wav_bytes()
        assert language == "ur"
        return {"provider": "stub", "model": "stub", "original_text": "اصل متن",
                "english_text": "Original text", "segments": [], "audio_seconds": duration,
                "needs_review": True}


def test_idempotent_upload_review_and_export(tmp_path):
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        recording_id = uuid4()
        url = f"/api/recordings/{recording_id}"
        query = {"filename": "clip.wav", "language": "ur"}
        first = client.post(url, params=query, content=wav_bytes())
        assert first.status_code == 201
        again = client.post(url, params=query, content=wav_bytes())
        assert again.status_code == 201
        assert len(client.get("/api/jobs").json()) == 1
        assert client.post(url, params=query, content=wav_bytes(0.2)).status_code == 409
        for _ in range(100):
            job = client.get(f"/api/jobs/{recording_id}").json()
            if job["status"] == "needs_review":
                break
            time.sleep(0.02)
        assert job["status"] == "needs_review"
        assert client.get(f"/api/jobs/{recording_id}/audio").content == wav_bytes()
        saved = client.put(f"/api/jobs/{recording_id}/review", json={
            "original_text": "درست", "english_text": "Corrected", "base_version": job['review_version']}).json()
        saved = client.post(f'/api/jobs/{recording_id}/approve', json={
            'base_version': saved['review_version'], 'revision': saved['current_revision']}).json()
        assert saved["status"] == "approved"
        assert saved["result"]["original_text"] == "اصل متن"
        assert "Corrected" in client.get(f"/api/jobs/{recording_id}/export.txt").text


def test_recording_waits_for_provider_key(tmp_path):
    with TestClient(create_app(tmp_path, GeminiTranscriber(""))) as client:
        recording_id = uuid4()
        response = client.post(f"/api/recordings/{recording_id}",
                               params={"filename": "clip.wav", "language": "ur"}, content=wav_bytes())
        assert response.status_code == 201
        assert response.json()["status"] == "awaiting_provider"
        assert client.post(f"/api/jobs/{recording_id}/process").status_code == 409


def test_failed_recording_can_be_retried_manually(tmp_path):
    class FailOnceProvider(StubProvider):
        def __init__(self):
            self.calls = 0

        def transcribe(self, path, language, duration):
            self.calls += 1
            if self.calls == 1:
                raise ProviderError("Gemini returned HTTP 503 (UNAVAILABLE).")
            return super().transcribe(path, language, duration)

    provider = FailOnceProvider()
    with TestClient(create_app(tmp_path, provider)) as client:
        recording_id = uuid4()
        client.post(f"/api/recordings/{recording_id}",
                    params={"filename": "clip.wav", "language": "ur"}, content=wav_bytes())
        for _ in range(100):
            job = client.get(f"/api/jobs/{recording_id}").json()
            if job["status"] == "failed":
                break
            time.sleep(0.02)
        assert job["status"] == "failed"
        assert client.post(f"/api/jobs/{recording_id}/process").status_code == 200
        for _ in range(100):
            job = client.get(f"/api/jobs/{recording_id}").json()
            if job["status"] == "needs_review":
                break
            time.sleep(0.02)
        assert job["status"] == "needs_review"
        assert job["error"] is None
