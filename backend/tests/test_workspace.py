import io
import json
import re
import zipfile
from pathlib import Path
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from colab_worker import process_bundle
from test_service import wav_bytes
from transcriber.app import create_app
from transcriber.providers import OpenAITranscriber, ProviderError
from transcriber.store import Store


def connect(client):
    html = client.get("/").text
    token = re.search(r"const token='([^']+)'", html).group(1)
    client.headers["X-PulsePak-Token"] = token
    return client


@pytest.fixture
def client(tmp_path):
    with TestClient(create_app(tmp_path, OpenAITranscriber(""))) as client:
        yield connect(client)


def upload(client, **query):
    return client.post("/api/jobs", params={"filename": "sample.wav", **query}, content=wav_bytes())


class FakeWhisper:
    def transcribe(self, path, language):
        assert path.read_bytes() == wav_bytes()
        return {"provider": "self_hosted_whisper", "model": "whisper-large-v3-turbo",
                "text": "السلام علیکم", "language": "ur", "segments": [], "audio_seconds": 0.1,
                "timings": {"transcription_seconds": 0.2}}


def test_manual_roundtrip_corrections_persistence_and_delete(client, tmp_path):
    job = upload(client, language="ur").json()
    assert job["status"] == "awaiting_colab"
    job_id = job["id"]
    assert client.get(f"/api/jobs/{job_id}/audio").content == wav_bytes()
    bundle = tmp_path / "job.zip"
    bundle.write_bytes(client.get(f"/api/jobs/{job_id}/bundle").content)
    result = process_bundle(bundle, tmp_path / "results", FakeWhisper())
    response = client.post(f"/api/jobs/{job_id}/result", content=result.read_bytes())
    assert response.status_code == 200
    assert response.json()["result"]["text"] == "السلام علیکم"
    assert client.post(f"/api/jobs/{job_id}/result", content=result.read_bytes()).status_code == 409
    assert client.put(f"/api/jobs/{job_id}/correction", content="edited متن".encode()).status_code == 200
    stored = Store(tmp_path).get(job_id)
    assert stored["corrected_text"] == "edited متن"
    assert stored["result"]["text"] == "السلام علیکم"
    assert client.delete(f"/api/jobs/{job_id}").status_code == 200
    assert not (tmp_path / (job_id + ".wav")).exists()
    assert client.get(f"/api/jobs/{job_id}").status_code == 404


def test_import_rejects_other_job_checksum_and_bad_metadata(client, tmp_path):
    job = upload(client).json()
    bundle = tmp_path / "job.zip"
    bundle.write_bytes(client.get(f'/api/jobs/{job["id"]}/bundle').content)
    output = json.loads(process_bundle(bundle, tmp_path / "results", FakeWhisper()).read_text(encoding="utf-8"))
    path = f'/api/jobs/{job["id"]}/result'
    for key, value in [("job_id", str(uuid4())), ("audio_sha256", "a" * 64)]:
        assert client.post(path, json={**output, key: value}).status_code == 409
    for change in [{"audio_seconds": 1}, {"segments": [{"start": 1, "end": 0, "text": "bad"}]},
                   {"model": "wrong"}, {"provider": "openai"}]:
        assert client.post(path, json={**output, "result": {**output["result"], **change}}).status_code == 422
    assert client.post(path, content=b"not json").status_code == 422
    assert client.post(path, content=b"x" * 2_000_001).status_code == 413
    assert client.get(f'/api/jobs/{job["id"]}').json()["status"] == "awaiting_colab"


def test_access_validation_and_missing_key(client, tmp_path, monkeypatch):
    assert client.get("/api/config", headers={"X-PulsePak-Token": "wrong"}).status_code == 401
    assert client.get("/", headers={"Host": "evil.example"}).status_code == 400
    assert client.get("/api/jobs", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/config").json()["openai_configured"] is False
    assert upload(client, provider_name="openai").status_code == 409
    assert upload(client, language="invalid").status_code == 422
    assert upload(client, provider_name="other").status_code == 422
    assert client.post("/api/jobs?filename=file.txt", content=b"hello").status_code == 415
    assert client.post("/api/jobs?filename=file.wav", content=b"").status_code == 400
    assert client.post("/api/jobs?filename=file.wav", content=b"fake audio").status_code == 422
    monkeypatch.setattr("transcriber.app.MAX_BYTES", 100)
    assert client.post("/api/jobs?filename=file.wav", content=iter([b"x" * 60, b"x" * 60])).status_code == 413
    assert list(tmp_path.glob("*.wav")) == []
    assert client.get("/api/jobs").json() == []


def test_notebook_is_standalone_and_code_compiles(client):
    notebook = client.get("/api/notebook").json()
    assert notebook["metadata"]["accelerator"] == "GPU"
    for cell in notebook["cells"]:
        if cell["cell_type"] == "code":
            assert cell["outputs"] == []
            compile("".join(cell["source"]), "notebook-cell", "exec")
    source_cell = "".join(notebook["cells"][2]["source"])
    assert "colab_worker.py" in source_cell
    assert "ngrok" not in source_cell


def test_bundle_rejects_unexpected_and_tampered_audio(client, tmp_path):
    job = upload(client).json()
    original = client.get(f'/api/jobs/{job["id"]}/bundle').content
    with zipfile.ZipFile(io.BytesIO(original)) as archive:
        manifest = archive.read("job.json")
    path = tmp_path / "tampered.zip"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("job.json", manifest)
        archive.writestr("audio.wav", b"tampered")
    with pytest.raises(ValueError, match="checksum"):
        process_bundle(path, tmp_path, FakeWhisper())
    with zipfile.ZipFile(path, "a") as archive:
        archive.writestr("../evil.py", b"bad")
    with pytest.raises(ValueError, match="Expected"):
        process_bundle(path, tmp_path, FakeWhisper())


def test_openai_exact_model_multipart_unicode_and_no_fake_timestamps(tmp_path):
    path = tmp_path / "sample.wav"
    path.write_bytes(wav_bytes())
    calls = []

    def handler(request):
        calls.append(request)
        assert str(request.url) == "https://api.openai.com/v1/audio/transcriptions"
        assert request.headers["Authorization"] == "Bearer test-secret"
        body = request.read()
        assert b'gpt-4o-transcribe' in body
        assert b'name="response_format"\r\n\r\njson' in body
        assert b'name="language"' not in body
        assert wav_bytes() in body
        return httpx.Response(200, json={"text": "السلام علیکم"})

    provider = OpenAITranscriber("test-secret", transport=httpx.MockTransport(handler))
    result = provider.transcribe(path, None, 0.1)
    assert len(calls) == 1 and result["text"] == "السلام علیکم"
    assert result["segments"] == [] and result["language"] is None


@pytest.mark.parametrize("status", [400, 401, 403, 413, 429, 500, 302])
def test_openai_errors_do_not_leak_or_retry(tmp_path, status):
    path = tmp_path / "sample.wav"
    path.write_bytes(wav_bytes())
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, text="SECRET_PROVIDER_DETAILS")

    provider = OpenAITranscriber("private-key", transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError) as caught:
        provider.transcribe(path, "pa", 0.1)
    assert len(calls) == 1
    assert "SECRET" not in str(caught.value) and "private-key" not in str(caught.value)


def test_openai_timeout_has_no_retry(tmp_path):
    path = tmp_path / "sample.wav"
    path.write_bytes(wav_bytes())
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("secret detail")

    with pytest.raises(ProviderError, match="billing may still have occurred"):
        OpenAITranscriber("key", httpx.MockTransport(handler)).transcribe(path, None, .1)
    assert len(calls) == 1


def test_openai_app_completion_and_restart_recovery(tmp_path):
    provider = OpenAITranscriber("fake", httpx.MockTransport(lambda request: httpx.Response(200, json={"text": "Hello"})))
    with TestClient(create_app(tmp_path, provider)) as client:
        connect(client)
        job = upload(client, provider_name="openai").json()
    # Lifespan waits for this single worker to finish before closing.
    store = Store(tmp_path)
    assert store.get(job["id"])["status"] == "completed"
    assert store.get(job["id"])["result"]["model"] == "gpt-4o-transcribe"
    job["status"] = "processing"
    store.save(job)
    recovered = Store(tmp_path).get(job["id"])
    assert recovered["status"] == "failed"
    assert "not retried" in recovered["error"]
