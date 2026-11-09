from copy import deepcopy
import hashlib
import json
import threading
import time

from fastapi.testclient import TestClient
import httpx
import pytest

from main_app.app import create_app
from main_app.diarization import validate_segments
from main_app.openai_provider import OpenAITranscriber
from test_service import wav_bytes
from test_versioned_review import seed
from transcriber.store import Store


def setup(path):
    job = seed(path)
    content = wav_bytes(1)
    job['audio_sha256'] = hashlib.sha256(content).hexdigest()
    Store(path).save(job)
    (path / (job['id'] + '.wav')).write_bytes(content)
    return job['id']


def document():
    return {'text': 'Separate rough words.', 'segments': [
        {'speaker': 'voice-1', 'start': 0, 'end': .6, 'text': 'Rough question'},
        {'speaker': 'voice-2', 'start': .5, 'end': 1, 'text': 'Rough answer'}]}


def wait(client, identifier, expected):
    for _ in range(200):
        run = client.get(f'/api/jobs/{identifier}/diarization').json()
        if run['status'] == expected:
            return run
        time.sleep(.01)
    raise AssertionError(run)


def provider(handler):
    return OpenAITranscriber('fake-speaker-key', httpx.MockTransport(handler))


def test_independent_run_preserves_approved_text_history_export_and_no_repeat_charge(tmp_path):
    identifier = setup(tmp_path)
    calls = []
    def handler(request):
        calls.append(request)
        content = request.read()
        assert b'gpt-4o-transcribe-diarize' in content
        assert b'diarized_json' in content and b'chunking_strategy' in content
        assert b'name="prompt"' not in content and b'name="language"' not in content
        assert b'filename="sample.wav"' in content
        assert request.url.path == '/v1/audio/transcriptions'
        return httpx.Response(200, json=document())
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f'/api/jobs/{identifier}'
        job = client.get(url).json()
        approved = client.post(url + '/approve', json={'base_version': job['review_version'], 'revision': job['current_revision']}).json()
        history = client.get(url + '/revisions').json()
        assert client.get(url + '/diarization').json()['status'] == 'not_started'
        assert client.post(url + '/diarize', json={}).status_code == 200
        run = wait(client, identifier, 'completed')
        assert len(run['speakers']) == 2 and run['roles'] == {}
        assert run['segments'][1]['overlap'] is True
        assert run['raw_response'] == document()
        assert client.get(url).json() == approved
        assert client.get(url + '/revisions').json() == history
        assert 'Rough question' not in client.get(url + '/export.txt').text
        assert client.post(url + '/diarize', json={}).json()['run_id'] == run['run_id']
        assert len(calls) == 1
        role_body = {'run_id': run['run_id'], 'base_version': run['version'], 'roles': {'voice-1': 'doctor', 'voice-2': 'patient'}}
        assigned = client.put(url + '/diarization/roles', json=role_body).json()
        assert assigned['role_source'] == 'user' and assigned['roles'] == role_body['roles']
        assert client.put(url + '/diarization/roles', json=role_body).status_code == 409
        role_body['base_version'] = assigned['version']; role_body['roles'] = {'voice-1': 'doctor', 'voice-2': 'doctor'}
        assert client.put(url + '/diarization/roles', json=role_body).status_code == 422
        assert client.get(url).json() == approved
        deleted = client.request('DELETE', url, json={'confirm': True, 'base_version': approved['review_version']})
        assert deleted.status_code == 200
        assert client.get(url + '/diarization').status_code == 404
        with Store(tmp_path).connect() as conn:
            assert conn.execute('SELECT count(*) FROM speaker_runs').fetchone()[0] == 0


def test_active_duplicate_delete_and_concurrent_review_are_safe(tmp_path):
    identifier = setup(tmp_path)
    entered, release = threading.Event(), threading.Event()
    calls = []
    def handler(request):
        calls.append(request); entered.set()
        assert release.wait(5)
        return httpx.Response(200, json=document())
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f'/api/jobs/{identifier}'
        job = client.get(url).json()
        try:
            first = client.post(url + '/diarize', json={}).json()
            assert entered.wait(3)
            assert client.post(url + '/diarize', json={}).json()['run_id'] == first['run_id']
            assert client.request('DELETE', url, json={'confirm': True, 'base_version': job['review_version']}).status_code == 409
            saved = client.put(url + '/review', json={'base_version': job['review_version'], 'original_text': 'Edited while running', 'english_text': 'English edit'}).json()
            assert client.post(url + '/approve', json={'base_version': saved['review_version'], 'revision': saved['current_revision']}).status_code == 200
        finally:
            release.set()
        wait(client, identifier, 'completed')
        final = client.get(url).json()
        assert final['corrected_original'] == 'Edited while running' and final['status'] == 'approved'
        assert len(calls) == 1


def test_failure_requires_explicit_retry_and_retains_previous_evidence(tmp_path):
    identifier = setup(tmp_path)
    calls = []
    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            bad = document(); bad['segments'][0]['end'] = 100
            return httpx.Response(200, json=bad)
        return httpx.Response(200, json=document())
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f'/api/jobs/{identifier}'
        before = client.get(url).json()
        client.post(url + '/diarize', json={})
        failed = wait(client, identifier, 'failed')
        assert failed['raw_response']['segments'][0]['end'] == 100
        assert client.post(url + '/diarize', json={}).status_code == 409
        assert len(calls) == 1 and client.get(url).json() == before
        client.post(url + '/diarize', json={'retry': True})
        complete = wait(client, identifier, 'completed')
        assert complete['attempt'] == 2 and complete['previous_attempt'] == failed
        assert len(calls) == 2


@pytest.mark.parametrize('change', [{'start': -1}, {'start': True}, {'end': float('nan')}, {'end': .0}, {'speaker': None}])
def test_invalid_segment_rejected_without_clipping(change):
    bad = deepcopy(document()); bad['segments'][0].update(change)
    with pytest.raises(ValueError):
        validate_segments(bad, 1)


@pytest.mark.parametrize('failure', ['missing', 'changed', 'http', 'timeout'])
def test_failures_leave_main_transcripts_available_no_automatic_requests(tmp_path, failure):
    identifier = setup(tmp_path)
    calls = []
    def handler(request):
        calls.append(request)
        if failure == 'timeout':
            raise httpx.ReadTimeout('fixture timeout', request=request)
        return httpx.Response(429, json={'error': {'message': 'quota'}})
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f'/api/jobs/{identifier}'
        before = client.get(url).json()
        path = tmp_path / (identifier + '.wav')
        if failure == 'missing': path.unlink()
        if failure == 'changed': path.write_bytes(b'changed bytes')
        response = client.post(url + '/diarize', json={})
        if failure == 'missing':
            assert response.status_code == 409
        else:
            assert response.status_code == 200
            assert wait(client, identifier, 'failed')['error']
        after = client.get(url).json()
        assert after['result'] == before['result'] and after['review_version'] == before['review_version']
        assert len(calls) == (1 if failure in {'http', 'timeout'} else 0)
        assert client.get(url + '/export.txt').status_code == 200


def test_restart_marks_interrupted_run_failed_without_request(tmp_path):
    identifier = setup(tmp_path)
    def handler(request):
        raise AssertionError('Recovery must not call provider')
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        baseline = client.get(f'/api/jobs/{identifier}').json()
    with Store(tmp_path).connect() as conn:
        conn.execute('INSERT INTO speaker_runs VALUES (?, ?)', (identifier, json.dumps({
            'status': 'processing', 'run_id': 'saved-test', 'version': 1, 'raw_response': {'text': 'evidence'}})))
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        run = client.get(f'/api/jobs/{identifier}/diarization').json()
        assert run['status'] == 'failed' and run['raw_response']['text'] == 'evidence'
        assert client.get(f'/api/jobs/{identifier}').json() == baseline
