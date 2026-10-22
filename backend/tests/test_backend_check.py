import json

import httpx
import pytest

from check_main_openai import upload_once, watch


def test_local_client_uploads_once_and_resume_only_polls(tmp_path):
    audio = tmp_path / 'audio.wav'
    audio.write_bytes(b'synthetic fixture')
    directory = tmp_path / 'result'
    calls = []
    def handler(request):
        calls.append(request.method)
        if request.url.path == '/api/config':
            return httpx.Response(200, json={'provider': 'openai', 'model': 'gpt-4o-transcribe',
                'translation_model': 'gpt-4.1-mini', 'configured': True})
        if request.method == 'POST':
            assert request.content == b'synthetic fixture'
            assert 'authorization' not in request.headers
            return httpx.Response(201, json={})
        return httpx.Response(200, json={'status': 'needs_review', 'result': {
            'original_text': 'اصل', 'english_text': 'Original'}})
    with httpx.Client(base_url='http://127.0.0.1:8001', transport=httpx.MockTransport(handler)) as client:
        job_id = upload_once(client, audio, directory)
        assert watch(client, directory, job_id, 1) == 0
        assert watch(client, directory, job_id, 1) == 0
    assert calls.count('POST') == 1
    assert json.loads((directory / 'test.json').read_text())['job_id'] == job_id
    assert (directory / 'source-transcript.txt').read_text(encoding='utf-8') == 'اصل'


def test_unconfigured_backend_never_uploads(tmp_path):
    audio = tmp_path / 'audio.wav'
    audio.write_bytes(b'fixture')
    calls = []
    def handler(request):
        calls.append(request.method)
        return httpx.Response(200, json={'configured': False})
    with httpx.Client(base_url='http://127.0.0.1:8001', transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ValueError):
            upload_once(client, audio, tmp_path / 'result')
    assert calls == ['GET']
    assert not (tmp_path / 'result').exists()
