import io
import threading
import wave
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from whisper_service.app import create_app
from whisper_service.engine import AudioTooLong, InvalidAudio, WhisperEngine, decode_audio
from whisper_service.settings import Settings

TOKEN = "test-token-" + "x" * 32
HEADERS = {"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/octet-stream"}


def wav_bytes(seconds=0.1, channels=1, rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as audio:
        audio.setnchannels(channels)
        audio.setsampwidth(2)
        audio.setframerate(rate)
        audio.writeframes(b"\x00\x00" * int(seconds * rate) * channels)
    return buffer.getvalue()


class StubEngine:
    loaded = False

    def __init__(self):
        self.calls = []
        self.failure = None

    def transcribe(self, path, language):
        self.calls.append((path, path.read_bytes(), language))
        if self.failure:
            raise self.failure
        return {"provider": "test", "text": "test transcript", "segments": [], "timings": {}}


@pytest.fixture
def service(tmp_path):
    engine = StubEngine()
    settings = Settings(token=TOKEN, temp_root=tmp_path, max_upload_bytes=1024)
    with TestClient(create_app(settings, engine)) as client:
        yield client, engine, tmp_path


def test_requires_non_placeholder_secret(monkeypatch):
    monkeypatch.delenv("WHISPER_API_TOKEN", raising=False)
    with pytest.raises(ValueError, match="WHISPER_API_TOKEN"):
        create_app()


@pytest.mark.parametrize("path,method", [("/health", "GET"), ("/transcriptions", "POST")])
def test_authentication_precedes_processing(service, path, method):
    client, engine, _ = service
    assert client.request(method, path).status_code == 401
    assert client.request(method, path, headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert not engine.calls


def test_health_does_not_load_model(service):
    client, engine, _ = service
    response = client.get("/health", headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["model_loaded"] is False
    assert not engine.calls


def test_transcription_normalizes_auto_and_deletes_upload(service):
    client, engine, directory = service
    response = client.post("/transcriptions", headers=HEADERS, content=b"sample")
    assert response.status_code == 200
    assert response.json()["request_id"]
    assert response.json()["timings"]["request_seconds"] >= 0
    path, content, language = engine.calls[0]
    assert content == b"sample" and language is None
    assert not path.exists()
    assert list(directory.iterdir()) == []


def test_punjabi_hint_and_unsupported_language(service):
    client, engine, _ = service
    assert client.post("/transcriptions?language=pa", headers=HEADERS, content=b"sample").status_code == 200
    assert engine.calls[0][2] == "pa"
    assert client.post("/transcriptions?language=invalid", headers=HEADERS, content=b"sample").status_code == 422
    assert len(engine.calls) == 1


def test_rejects_empty_wrong_type_and_oversized_inputs(service):
    client, engine, directory = service
    assert client.post("/transcriptions", headers=HEADERS, content=b"").status_code == 400
    assert client.post("/transcriptions", headers={**HEADERS, "Content-Type": "application/json"}, content=b"{}").status_code == 415
    assert client.post("/transcriptions", headers=HEADERS, content=b"x" * 1025).status_code == 413
    # A chunked request has no declared length; the streaming limit still applies.
    response = client.post("/transcriptions", headers=HEADERS, content=iter([b"x" * 600, b"x" * 600]))
    assert response.status_code == 413
    assert not engine.calls
    assert list(directory.iterdir()) == []


@pytest.mark.parametrize("error,status", [(InvalidAudio("Invalid recording"), 422), (AudioTooLong("Too long"), 413), (RuntimeError("private/internal details"), 503)])
def test_failures_cleanup_and_release_worker(service, error, status):
    client, engine, directory = service
    engine.failure = error
    response = client.post("/transcriptions", headers=HEADERS, content=b"sample")
    assert response.status_code == status
    assert "private/internal details" not in response.text
    assert list(directory.iterdir()) == []
    engine.failure = None
    assert client.post("/transcriptions", headers=HEADERS, content=b"sample").status_code == 200


def test_busy_worker_does_not_run_two_inferences(service):
    client, engine, _ = service
    entered, release = threading.Event(), threading.Event()
    original = engine.transcribe

    def blocked(path, language):
        entered.set()
        assert release.wait(5)
        return original(path, language)

    engine.transcribe = blocked
    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(client.post, "/transcriptions", headers=HEADERS, content=b"sample")
        try:
            assert entered.wait(5)
            assert client.get("/health", headers=HEADERS).json()["busy"] is True
            response = client.post("/transcriptions", headers=HEADERS, content=b"other")
            assert response.status_code == 429
            assert response.headers["retry-after"] == "10"
        finally:
            release.set()
        assert pending.result().status_code == 200
    assert len(engine.calls) == 1


def test_real_decoder_resamples_and_enforces_duration(tmp_path):
    path = tmp_path / "audio.bin"
    path.write_bytes(wav_bytes(seconds=0.25, channels=2, rate=44100))
    audio = decode_audio(path, 1)
    assert audio.shape == (4000,)
    assert str(audio.dtype) == "float32"
    path.write_bytes(wav_bytes(seconds=1.1))
    with pytest.raises(AudioTooLong):
        decode_audio(path, 1)
    path.write_bytes(b"not audio")
    with pytest.raises(InvalidAudio):
        decode_audio(path, 1)


def test_engine_consumes_lazy_segments_and_preserves_unicode(tmp_path):
    path = tmp_path / "audio.bin"
    path.write_bytes(wav_bytes())
    engine = WhisperEngine(Settings(token=TOKEN))
    consumed = []

    def transcribe(audio, **kwargs):
        assert kwargs["language"] == "ur"
        assert kwargs["task"] == "transcribe"

        def segments():
            consumed.append(True)
            yield SimpleNamespace(start=0.0, end=0.1, text=" السلام علیکم ")

        return segments(), SimpleNamespace(language="ur")

    engine.model = SimpleNamespace(transcribe=transcribe)
    result = engine.transcribe(path, "ur")
    assert consumed == [True]
    assert result["text"] == "السلام علیکم"
    assert result["runtime"]["model_loaded_this_request"] is False
    assert result["audio_seconds"] == pytest.approx(0.1)
