import json
import time
from uuid import uuid4

import httpx
from fastapi.testclient import TestClient

from main_app.app import create_app
from main_app.gemini import GeminiTranscriber, normalize_output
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
            "original_text": "درست", "english_text": "Corrected", "approved": True}).json()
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
