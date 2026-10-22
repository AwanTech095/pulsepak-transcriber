import json
import hashlib
from email.parser import BytesParser
from email.policy import default
import time
from uuid import uuid4

import httpx
import pytest
from fastapi.testclient import TestClient

from main_app.app import create_app
from main_app.config import load_openai_key
from main_app.errors import ProviderError
from main_app.openai_provider import OpenAITranscriber
from transcriber.store import Store
from test_service import wav_bytes
from check_openai_transcription import PROMPT_PATH, transcribe_once


def translation(text="Sixty-eight years.", finish="stop"):
    return {"choices": [{"finish_reason": finish, "message": {"content": text}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 5}}


def wait_for(client, job_id, expected):
    for _ in range(200):
        job = client.get(f"/api/jobs/{job_id}").json()
        if job["status"] == expected:
            return job
        time.sleep(.01)
    raise AssertionError(f"Job did not reach {expected}: {job['status']}")


def test_validated_reference_prompt_source_translation_saved_through_app(tmp_path):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        assert request.headers["Authorization"] == "Bearer fake-key"
        if request.url.path == "/v1/audio/transcriptions":
            body = request.read()
            assert b'gpt-4o-transcribe' in body
            assert b'name="prompt"' in body
            assert b'name="language"' not in body  # Preserve tested automatic language behavior.
            assert wav_bytes() in body
            message = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + request.headers['content-type'] + '\r\nMIME-Version: 1.0\r\n\r\n').encode() + body)
            sent_prompt = next(part.get_payload(decode=True) for part in message.iter_parts()
                               if part.get_param('name', header='content-disposition') == 'prompt')
            assert hashlib.sha256(sent_prompt).hexdigest() == 'dee2ad8bdc337af56e4d6aabe3812477d06cc56373239f500abb6a84008f06ef'
            sent_file = next(part for part in message.iter_parts()
                             if part.get_param('name', header='content-disposition') == 'file')
            assert sent_file.get_filename() == 'clip.wav'
            return httpx.Response(200, json={"text": "اڑسٹھ سال جی۔"})
        assert request.url.path == "/v1/chat/completions"
        payload = json.loads(request.content)
        assert payload["model"] == "gpt-4.1-mini" and payload["store"] is False
        assert payload['temperature'] == 0
        assert hashlib.sha256(payload['messages'][0]['content'].encode()).hexdigest() == '5746f575c7c30fb80b5d274882a365fa98c372f24cbf439ce8e5cd5a34137a30'
        assert payload["messages"][1]["content"] == "اڑسٹھ سال جی۔"
        return httpx.Response(200, json=translation())
    provider = OpenAITranscriber("fake-key", httpx.MockTransport(handler))
    with TestClient(create_app(tmp_path, provider)) as client:
        config = client.get('/api/config').json()
        assert config['provider'] == 'openai' and config['configured'] is True
        assert config['model'] == 'gpt-4o-transcribe'
        assert config['translation_model'] == 'gpt-4.1-mini'
        assert 'fake-key' not in json.dumps(config)
        job_id = uuid4()
        url = f'/api/recordings/{job_id}'
        assert client.post(url, params={'filename': 'clip.wav', 'language': 'pa'}, content=wav_bytes()).status_code == 201
        job = wait_for(client, job_id, 'needs_review')
        assert job['result']['original_text'] == 'اڑسٹھ سال جی۔'
        assert job['result']['english_text'] == 'Sixty-eight years.'
        assert job['result']['segments'] == [] and job['result']['speaker_turns'] == []
        assert job['processing_stage'] == 'complete'
        assert job['result']['provider_outputs']['transcription']['metadata']['upload_filename'] == 'clip.wav'
        assert job['result']['provider_outputs']['transcription']['metadata']['input_filename'] == str(job_id) + '.wav'
        assert job['result']['provider_outputs']['transcription']['prompt_sha256'] == 'dee2ad8bdc337af56e4d6aabe3812477d06cc56373239f500abb6a84008f06ef'
        client.post(url, params={'filename': 'clip.wav'}, content=wav_bytes())
        assert len(calls) == 2  # Duplicate upload did not charge again.
        saved = client.put(f'/api/jobs/{job_id}/review', json={
            'original_text': 'reviewed', 'english_text': 'Reviewed English', 'base_version': job['review_version']}).json()
        assert saved['result']['original_text'] == 'اڑسٹھ سال جی۔'
        assert 'Reviewed English' in client.get(f'/api/jobs/{job_id}/export.txt').text
    persisted = Store(tmp_path).get(str(job_id))
    assert persisted['corrected_original'] == 'reviewed'
    assert persisted['result']['provider_outputs']['translation']['raw_response'] == translation()


def test_translation_failure_keeps_source_and_retry_after_restart_skips_asr(tmp_path):
    calls = []
    def handler(request):
        calls.append(request.url.path)
        if request.url.path.endswith('/transcriptions'):
            return httpx.Response(200, json={'text': 'اڑسٹھ سال جی۔'})
        if calls.count('/v1/chat/completions') == 1:
            return httpx.Response(429, json={'error': {'message': 'private provider details fake-key'}})
        return httpx.Response(200, json=translation())
    provider = OpenAITranscriber('fake-key', httpx.MockTransport(handler))
    job_id = uuid4()
    with TestClient(create_app(tmp_path, provider)) as client:
        client.post(f'/api/recordings/{job_id}', params={'filename': 'clip.wav'}, content=wav_bytes())
        failed = wait_for(client, job_id, 'failed')
        assert failed['result']['original_text'] == 'اڑسٹھ سال جی۔'
        assert failed['result']['english_text'] == ''
        assert failed['processing_stage'] == 'translating'
        assert 'fake-key' not in failed['error'] and 'private provider' not in failed['error']
    with TestClient(create_app(tmp_path, provider)) as client:
        assert client.post(f'/api/jobs/{job_id}/process').status_code == 200
        job = wait_for(client, job_id, 'needs_review')
        assert job['result']['english_text'] == 'Sixty-eight years.'
        assert calls == ['/v1/audio/transcriptions', '/v1/chat/completions', '/v1/chat/completions']


@pytest.mark.parametrize('status', [400, 401, 403, 429, 500, 302])
def test_asr_error_never_translates_retries_or_leaks(tmp_path, status):
    path = tmp_path / 'clip.wav'
    path.write_bytes(wav_bytes())
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(status, json={'error': {'message': 'private-key sensitive details'}})
    with pytest.raises(ProviderError) as caught:
        OpenAITranscriber('private-key', httpx.MockTransport(handler)).transcribe(path, 'ur', .1)
    assert len(calls) == 1
    assert 'private-key' not in str(caught.value) and 'sensitive' not in str(caught.value)


def test_truncated_translation_retains_raw_and_source_but_not_english(tmp_path):
    path = tmp_path / 'clip.wav'
    path.write_bytes(wav_bytes())
    checkpoints = []
    def handler(request):
        if request.url.path.endswith('/transcriptions'):
            return httpx.Response(200, json={'text': 'اصل'})
        return httpx.Response(200, json=translation('partial output', 'length'))
    with pytest.raises(ProviderError, match='translation'):
        OpenAITranscriber('fake', httpx.MockTransport(handler)).transcribe(path, None, .1,
            checkpoint=lambda stage, result: checkpoints.append(result))
    last = checkpoints[-1]
    assert last['original_text'] == 'اصل' and last['english_text'] == ''
    assert last['provider_outputs']['translation']['raw_response']['choices'][0]['finish_reason'] == 'length'


def test_changed_audio_does_not_reuse_old_source(tmp_path):
    path = tmp_path / 'clip.wav'
    path.write_bytes(wav_bytes())
    calls = []
    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={'text': 'source'} if request.url.path.endswith('/transcriptions') else translation('English'))
    provider = OpenAITranscriber('fake', httpx.MockTransport(handler))
    result = provider.transcribe(path, None, .1)
    path.write_bytes(wav_bytes(.2))
    provider.transcribe(path, None, .2, previous_result=result)
    assert calls.count('/v1/audio/transcriptions') == 2


def test_backend_key_file_persists_and_environment_has_priority(tmp_path, monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    path = tmp_path / '.env'
    path.write_text('# local config\nOPENAI_API_KEY="fake-file-key"\n', encoding='utf-8-sig')
    assert load_openai_key(path) == 'fake-file-key'
    assert load_openai_key(path) == 'fake-file-key'
    monkeypatch.setenv('OPENAI_API_KEY', 'fake-environment-key')
    assert load_openai_key(path) == 'fake-environment-key'


def test_missing_key_never_processes_or_leaks_configuration(tmp_path, monkeypatch):
    monkeypatch.setattr('main_app.app.load_openai_key', lambda: '')
    with TestClient(create_app(tmp_path)) as client:
        assert client.get('/api/config').json()['configured'] is False
        job_id = uuid4()
        job = client.post(f'/api/recordings/{job_id}', params={'filename': 'clip.wav'}, content=wav_bytes()).json()
        assert job['status'] == 'awaiting_provider'
        assert client.post(f'/api/jobs/{job_id}/process').status_code == 409


def test_completed_checkpoint_reuses_both_paid_results(tmp_path):
    path = tmp_path / 'clip.wav'
    path.write_bytes(wav_bytes())
    calls = []
    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, json={'text': 'source'} if request.url.path.endswith('/transcriptions') else translation('English'))
    provider = OpenAITranscriber('fake', httpx.MockTransport(handler))
    saved = provider.transcribe(path, None, .1)
    recovered = provider.transcribe(path, None, .1, previous_result=saved)
    assert len(calls) == 2
    assert recovered['original_text'] == 'source' and recovered['english_text'] == 'English'


def test_backend_factory_loads_file_key_without_a_prompt(tmp_path, monkeypatch):
    monkeypatch.delenv('OPENAI_API_KEY', raising=False)
    path = tmp_path / '.env'
    path.write_text('OPENAI_API_KEY=fake-file-key\n', encoding='utf-8')
    monkeypatch.setattr('main_app.app.load_openai_key', lambda: load_openai_key(path))
    with TestClient(create_app(tmp_path / 'data')) as client:
        config = client.get('/api/config').json()
        assert config['configured'] is True and config['provider'] == 'openai'
        assert 'fake-file-key' not in json.dumps(config)


def test_standalone_and_backend_asr_request_equivalence_and_no_punjabi_rewriting(tmp_path):
    path = tmp_path / 'same-recording.wav'
    path.write_bytes(wav_bytes())
    captured = []
    provider_source = 'توڑی عمر کننی ہے؟'
    def handler(request):
        if request.url.path == '/v1/audio/transcriptions':
            mime = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + request.headers['content-type'] + '\r\nMIME-Version: 1.0\r\n\r\n').encode()
                + request.read())
            parts = {part.get_param('name', header='content-disposition'):
                     (part.get_filename(), part.get_content_type(), part.get_payload(decode=True))
                     for part in mime.iter_parts()}
            captured.append((str(request.url), parts))
            return httpx.Response(200, json={'text': provider_source})
        return httpx.Response(200, json=translation('How old are you?'))
    transport = httpx.MockTransport(handler)
    prompt = PROMPT_PATH.read_text(encoding='utf-8').strip()
    standalone, metadata = transcribe_once(path, 'fake', prompt, transport=transport)
    result = OpenAITranscriber('fake', transport).transcribe(path, 'pa', .1)
    assert captured[0] == captured[1]
    assert set(captured[0][1]) == {'model', 'response_format', 'prompt', 'file'}
    assert standalone['text'] == result['original_text'] == provider_source
    assert result['provider_outputs']['transcription']['raw_response']['text'] == provider_source
    assert metadata['request_settings']['temperature_explicitly_sent'] is False


def test_standalone_original_file_and_backend_uuid_file_have_identical_asr_parts(tmp_path):
    original = tmp_path / 'original-recording.wav'
    stored = tmp_path / '9f1a5cba-6269-42c9-8bc9-f957c531ab7a.wav'
    original.write_bytes(wav_bytes())
    stored.write_bytes(original.read_bytes())
    captured = []
    def handler(request):
        if request.url.path.endswith('/transcriptions'):
            mime = BytesParser(policy=default).parsebytes(
                ('Content-Type: ' + request.headers['content-type'] + '\r\nMIME-Version: 1.0\r\n\r\n').encode()
                + request.read())
            captured.append({part.get_param('name', header='content-disposition'):
                (part.get_filename(), part.get_content_type(), part.get_payload(decode=True))
                for part in mime.iter_parts()})
            return httpx.Response(200, json={'text': 'توہاڈی عمر کننی ہے؟'})
        return httpx.Response(200, json=translation('How old are you?'))
    transport = httpx.MockTransport(handler)
    transcribe_once(original, 'fake', PROMPT_PATH.read_text(encoding='utf-8').strip(), transport=transport)
    result = OpenAITranscriber('fake', transport).transcribe(
        stored, None, .1, original_filename=original.name)
    assert captured[0] == captured[1]
    assert result['provider_outputs']['transcription']['metadata']['upload_filename'] == original.name
    assert stored.read_bytes() == original.read_bytes()
