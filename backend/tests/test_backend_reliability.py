import asyncio
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
from types import SimpleNamespace
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
import httpx
import pytest
from starlette.requests import ClientDisconnect

from main_app.app import create_app, read_bounded
from main_app.openai_provider import OpenAITranscriber
from main_app.runtime import StoreLease
from test_main_openai import translation, wait_for
from test_service import wav_bytes
from test_versioned_review import approve, payload
from transcriber.store import Store


class CountProvider:
    api_key = 'fake-offline-key'
    def __init__(self, gate=None):
        self.calls = []
        self.gate = gate
        self.started = threading.Event()

    def transcribe(self, path, language, duration):
        self.calls.append(path.read_bytes())
        self.started.set()
        if self.gate:
            assert self.gate.wait(5)
        return {'provider': 'stub', 'model': 'stub', 'original_text': 'اصل متن',
                'english_text': 'Saved English', 'segments': [], 'audio_seconds': duration}


@pytest.mark.parametrize('second,expected', [('same', [201, 201]), ('different', [201, 409]), ('invalid', [201, 422])])
def test_concurrent_uploads_keep_one_valid_file_and_one_provider_attempt(tmp_path, monkeypatch, second, expected):
    import main_app.app as module
    decode = module.decode_audio
    barrier = threading.Barrier(2)
    def overlap(path, limit):
        barrier.wait(timeout=5)
        return decode(path, limit)
    monkeypatch.setattr(module, 'decode_audio', overlap)
    provider = CountProvider()
    identifier = str(uuid4())
    first = wav_bytes()
    other = first if second == 'same' else wav_bytes(.2) if second == 'different' else b'invalid audio'
    with TestClient(create_app(tmp_path, provider)) as client:
        def upload(content):
            return client.post(f'/api/recordings/{identifier}', params={'filename': 'same.wav'}, content=content)
        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(upload, first), pool.submit(upload, other)
            responses = [a.result(), b.result()]
        assert sorted(response.status_code for response in responses) == expected
        job = wait_for(client, identifier, 'needs_review')
        stored = (tmp_path / (identifier + '.wav')).read_bytes()
        assert stored in (first, other)
        assert hashlib.sha256(stored).hexdigest() == job['audio_sha256']
        assert provider.calls == [stored]
        assert len(job['attempts']) == 1 and job['attempts'][0]['status'] == 'completed'
        assert job['processing_stage'] == 'complete'
        assert list(tmp_path.glob('.upload-*')) == []


def test_concurrent_manual_retries_schedule_one_attempt(tmp_path):
    gate = threading.Event()
    provider = CountProvider(gate)
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, provider)) as client:
        content = wav_bytes()
        (tmp_path / (identifier + '.wav')).write_bytes(content)
        store = Store(tmp_path, recover=False)
        store.save({'id': identifier, 'filename': 'retry.wav', 'extension': '.wav', 'status': 'failed',
                    'language': 'ur', 'audio_seconds': .1, 'audio_sha256': hashlib.sha256(content).hexdigest(),
                    'result': None, 'corrected_original': None, 'corrected_english': None, 'error': 'prior failure'})
        try:
            with ThreadPoolExecutor(max_workers=2) as pool:
                a = pool.submit(client.post, f'/api/jobs/{identifier}/process')
                b = pool.submit(client.post, f'/api/jobs/{identifier}/process')
                assert sorted([a.result().status_code, b.result().status_code]) == [200, 409]
            assert provider.started.wait(3)
        finally:
            gate.set()
        job = wait_for(client, identifier, 'needs_review')
        assert len(provider.calls) == len(job['attempts']) == 1


def test_second_backend_cannot_recover_or_interrupt_first_active_store(tmp_path):
    gate = threading.Event()
    provider = CountProvider(gate)
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, provider)) as client:
        client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes())
        try:
            assert provider.started.wait(3)
            with pytest.raises(RuntimeError, match='Another backend'):
                with TestClient(create_app(tmp_path, CountProvider())):
                    pass
            assert client.get(f'/api/jobs/{identifier}').json()['status'] == 'processing'
        finally:
            gate.set()
        wait_for(client, identifier, 'needs_review')


def test_os_lease_released_after_child_process_stops(tmp_path):
    script = ('from pathlib import Path; import sys,time; from main_app.runtime import StoreLease; '
              'lease=StoreLease(Path(sys.argv[1])); lease.acquire(); print("locked",flush=True); time.sleep(30)')
    env = {**os.environ, 'PYTHONPATH': str(Path(__file__).resolve().parents[1])}
    # Windows venv python.exe can be a redirector; terminate the actual test
    # interpreter, not only a launcher that leaves its interpreter running.
    executable = getattr(sys, '_base_executable', sys.executable)
    child = subprocess.Popen([executable, '-c', script, str(tmp_path)], env=env,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    try:
        assert child.stdout.readline().strip() == 'locked'
        with pytest.raises(RuntimeError, match='Another backend'):
            StoreLease(tmp_path).acquire()
    finally:
        child.terminate()
        child.wait(timeout=5)
        child.stdout.close()
        child.stderr.close()
    lease = StoreLease(tmp_path)
    lease.acquire()
    lease.release()


def test_interrupted_translation_checkpoint_is_retained_and_manual_retry_skips_asr(tmp_path):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith('/transcriptions'):
            return httpx.Response(200, json={'text': 'محفوظ متن'})
        if calls.count('/v1/chat/completions') == 1:
            return httpx.Response(429, json={'error': {'message': 'fake private detail'}})
        return httpx.Response(200, json=translation('Saved source translation'))
    provider = OpenAITranscriber('fake', httpx.MockTransport(handler))
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, provider)) as client:
        client.post(f'/api/recordings/{identifier}', params={'filename': 'sample.wav'}, content=wav_bytes())
        failed = wait_for(client, identifier, 'failed')
        assert failed['attempts'][0]['provider_status_code'] == 429
        assert failed['result']['stages']['translation'] == 'failed'
    # Persist the same state as a process that stopped after its source checkpoint.
    store = Store(tmp_path, recover=False)
    job = store.get(identifier)
    source_evidence = job['result']['provider_outputs']['transcription']
    job['status'] = 'processing'
    job['attempts'][-1]['status'] = 'processing'
    store.save(job)
    orphan = tmp_path / '.upload-interrupted.wav'
    orphan.write_bytes(b'partial upload')
    untouched = tmp_path / 'keep.txt'
    untouched.write_text('unrelated', encoding='utf-8')
    with TestClient(create_app(tmp_path, provider)) as client:
        recovered = client.get(f'/api/jobs/{identifier}').json()
        assert recovered['status'] == 'failed' and recovered['attempts'][0]['status'] == 'interrupted'
        assert recovered['result']['provider_outputs']['transcription'] == source_evidence
        assert len(calls) == 2 and not orphan.exists() and untouched.exists()
        assert client.post(f'/api/jobs/{identifier}/process').status_code == 200
        ready = wait_for(client, identifier, 'needs_review')
        assert calls == ['/v1/audio/transcriptions', '/v1/chat/completions', '/v1/chat/completions']
        assert len(ready['attempts']) == 2 and ready['attempts'][1]['status'] == 'completed'


def test_tampered_saved_audio_is_not_sent_to_provider(tmp_path):
    provider = CountProvider()
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, provider)) as client:
        store = Store(tmp_path, recover=False)
        (tmp_path / (identifier + '.wav')).write_bytes(wav_bytes(.2))
        store.save({'id': identifier, 'filename': 'clip.wav', 'extension': '.wav', 'status': 'failed',
                    'language': 'ur', 'audio_seconds': .1, 'audio_sha256': hashlib.sha256(wav_bytes()).hexdigest(),
                    'result': None, 'corrected_original': None, 'corrected_english': None})
        client.post(f'/api/jobs/{identifier}/process')
        failed = wait_for(client, identifier, 'failed')
        assert 'differs from' in failed['error'] and provider.calls == []


def test_database_save_failure_can_resume_matching_published_audio(tmp_path, monkeypatch):
    provider = CountProvider()
    identifier = str(uuid4())
    save = Store.save
    def fail_queued(store, job):
        if job['status'] == 'queued':
            raise sqlite3.OperationalError('simulated unavailable disk')
        return save(store, job)
    with TestClient(create_app(tmp_path, provider)) as client:
        with monkeypatch.context() as patch:
            patch.setattr(Store, 'save', fail_queued)
            response = client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes())
            assert response.status_code == 503 and provider.calls == []
        assert client.get(f'/api/jobs/{identifier}').status_code == 404
        assert list(tmp_path.glob('.upload-*')) == []
        assert client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes()).status_code == 201
        wait_for(client, identifier, 'needs_review')
        assert provider.calls == [wav_bytes()]


def test_orphan_audio_with_different_bytes_is_never_overwritten(tmp_path):
    identifier = str(uuid4())
    provider = CountProvider()
    with TestClient(create_app(tmp_path, provider)) as client:
        target = tmp_path / (identifier + '.wav')
        target.write_bytes(b'keep original orphan')
        assert client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes()).status_code == 409
        assert target.read_bytes() == b'keep original orphan' and not provider.calls
        assert list(tmp_path.glob('.upload-*')) == []


def test_timeout_does_not_automatically_repeat_paid_request(tmp_path):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        raise httpx.ReadTimeout('private timeout detail', request=request)
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, OpenAITranscriber('fake', httpx.MockTransport(handler)))) as client:
        client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes())
        job = wait_for(client, identifier, 'failed')
        assert len(calls) == 1 and len(job['attempts']) == 1
        assert 'may have been billed' in job['error'] and 'private timeout' not in job['error']
        assert job['attempts'][0]['finished_at']


def test_interrupted_stream_does_not_accept_partial_audio():
    async def stream():
        yield b'partial'
        raise ClientDisconnect()
    with pytest.raises(HTTPException) as caught:
        asyncio.run(read_bounded(SimpleNamespace(stream=stream)))
    assert caught.value.status_code == 400


def test_cleanup_warning_and_restart_retry_for_private_upload_file(tmp_path, monkeypatch):
    unlink = Path.unlink
    def deny_cleanup(path, *args, **kwargs):
        if path.name.startswith('.upload-') and path.exists():
            raise PermissionError('simulated temp cleanup failure')
        return unlink(path, *args, **kwargs)
    with TestClient(create_app(tmp_path, CountProvider())) as client:
        with monkeypatch.context() as patch:
            patch.setattr(Path, 'unlink', deny_cleanup)
            assert client.post(f'/api/recordings/{uuid4()}', params={'filename': 'bad.wav'}, content=b'invalid').status_code == 422
        assert client.get('/api/config').json()['storage_warnings']
        assert len(list(tmp_path.glob('.upload-*'))) == 1
    with TestClient(create_app(tmp_path, CountProvider())) as client:
        assert not list(tmp_path.glob('.upload-*'))
        assert client.get('/api/config').json()['storage_warnings'] == []


def test_scheduling_failure_keeps_audio_and_allows_explicit_retry(tmp_path, monkeypatch):
    provider = CountProvider()
    identifier = str(uuid4())
    def stopping(*args, **kwargs):
        raise RuntimeError('simulated shutdown')
    with TestClient(create_app(tmp_path, provider)) as client:
        with monkeypatch.context() as patch:
            patch.setattr('main_app.app.ThreadPoolExecutor.submit', stopping)
            result = client.post(f'/api/recordings/{identifier}', params={'filename': 'clip.wav'}, content=wav_bytes())
            assert result.status_code == 201 and result.json()['status'] == 'failed'
            assert client.post(f'/api/jobs/{identifier}/process').status_code == 503
            assert client.get(f'/api/jobs/{identifier}').json()['audio_available'] is True
            assert provider.calls == []
        assert client.post(f'/api/jobs/{identifier}/process').status_code == 200
        wait_for(client, identifier, 'needs_review')
        assert len(provider.calls) == 1


@pytest.mark.parametrize('mode,status', [('empty', 400), ('invalid', 422), ('oversize', 413), ('too_long', 422)])
def test_invalid_intake_does_not_leave_audio_or_jobs(tmp_path, monkeypatch, mode, status):
    import main_app.app as module
    provider = CountProvider()
    content = b'' if mode == 'empty' else b'bad container' if mode == 'invalid' else wav_bytes()
    if mode == 'oversize':
        monkeypatch.setattr(module, 'MAX_BYTES', 20)
    if mode == 'too_long':
        monkeypatch.setattr(module, 'MAX_SECONDS', .05)
    with TestClient(create_app(tmp_path, provider)) as client:
        response = client.post(f'/api/recordings/{uuid4()}', params={'filename': 'clip.wav'}, content=content)
        assert response.status_code == status
        assert client.get('/api/jobs').json() == [] and not provider.calls
        assert list(tmp_path.glob('*.wav')) == [] and list(tmp_path.glob('.upload-*')) == []


def test_synthetic_ten_minute_end_to_end_processing_review_export_reopen_delete(tmp_path):
    calls = []
    source = 'آپ کی عمر؟\n\nاڑسٹھ سال۔ Urology department'
    english = 'Your age?\n\nSixty-eight years. Urology department'
    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={'text': source} if request.url.path.endswith('/transcriptions') else translation(english))
    provider = OpenAITranscriber('fake-offline', httpx.MockTransport(handler))
    identifier = str(uuid4())
    with TestClient(create_app(tmp_path, provider)) as client:
        assert client.post(f'/api/recordings/{identifier}', params={'filename': 'ten-minute.wav'}, content=wav_bytes(600)).status_code == 201
        ready = wait_for(client, identifier, 'needs_review')
        assert ready['audio_seconds'] == 600 and ready['audio_available'] is True
        revised = client.put(f'/api/jobs/{identifier}/review', json=payload(ready, source, english + '\nReviewed.')).json()
        approved = approve(client, revised).json()
        assert 'APPROVED' in client.get(f'/api/jobs/{identifier}/export.txt', params={'revision': 2}).text
    with TestClient(create_app(tmp_path, provider)) as client:
        reopened = client.get(f'/api/jobs/{identifier}').json()
        assert reopened['approved_revision'] == approved['approved_revision'] == 2
        assert 'Reviewed.' in client.get(f'/api/jobs/{identifier}/export.html').text
        assert len(calls) == 2
        assert client.request('DELETE', f'/api/jobs/{identifier}', json={'confirm': True, 'base_version': reopened['review_version']}).status_code == 200
        assert client.get(f'/api/jobs/{identifier}').status_code == 404
