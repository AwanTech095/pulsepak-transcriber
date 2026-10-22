import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from main_app.app import create_app
from main_app.lifecycle import Lifecycle
from test_main_app import StubProvider
from test_service import wav_bytes
from test_versioned_review import approve, payload, seed
from transcriber.store import Store


def with_audio(directory, status='needs_review'):
    job = seed(directory, status)
    target = directory / (job['id'] + '.wav')
    target.write_bytes(wav_bytes())
    return job, target


def remove(client, job_id, version=None, confirm=True):
    return client.request('DELETE', f'/api/jobs/{job_id}', json={'confirm': confirm, 'base_version': version})


def test_confirmed_delete_removes_audio_all_versions_events_raw_and_blocks_resurrection(tmp_path):
    original, target = with_audio(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        first = client.get(url).json()
        edited = client.put(url + '/review', json=payload(first)).json()
        approved = approve(client, edited).json()
        assert remove(client, original['id'], approved['review_version']).json()['deleted'] is True
        assert not target.exists()
        assert client.get(url).status_code == 404
        assert client.get(url + '/audio').status_code == 404
        assert client.get(url + '/revisions').status_code == 404
        assert client.get(url + '/export.txt').status_code == 404
        assert client.get('/api/jobs').json() == []
        assert remove(client, original['id'], approved['review_version']).status_code == 200
        response = client.post(f"/api/recordings/{original['id']}", params={'filename': 'sample.wav'}, content=wav_bytes())
        assert response.status_code == 410 and not target.exists()
    store = Store(tmp_path)
    with store.connect() as conn:
        for table in ('jobs', 'transcript_revisions', 'transcript_review_events'):
            assert conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0
        tombstone = conn.execute('SELECT * FROM recording_tombstones').fetchone()
        assert tombstone[0] == original['id'] and len(tombstone) == 2
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert client.get('/api/jobs').json() == []
        assert client.post(f"/api/recordings/{original['id']}", params={'filename': 'sample.wav'}, content=wav_bytes()).status_code == 410


def test_confirmation_and_fresh_review_token_required(tmp_path):
    original, target = with_audio(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        assert remove(client, original['id'], initial['review_version'], confirm=False).status_code == 422
        assert client.request('DELETE', url, json={}).status_code == 422
        assert remove(client, original['id']).status_code == 409
        saved = client.put(url + '/review', json=payload(initial)).json()
        assert remove(client, original['id'], initial['review_version']).status_code == 409
        assert target.exists() and client.get(url).json() == saved


@pytest.mark.parametrize('status', ['queued', 'processing'])
def test_active_jobs_cannot_be_deleted(tmp_path, status):
    original, target = with_audio(tmp_path)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        store = Store(tmp_path)
        job = store.get(original['id'])
        job['status'] = status
        store.save(job)
        assert remove(client, original['id']).status_code == 409
        assert target.exists()


def test_audio_cleanup_failure_is_visible_blocks_use_and_can_be_retried(tmp_path, monkeypatch):
    original, target = with_audio(tmp_path)
    url = f"/api/jobs/{original['id']}"
    unlink = Path.unlink
    def deny_selected(path, *args, **kwargs):
        if path == target:
            raise PermissionError('simulated Windows file lock')
        return unlink(path, *args, **kwargs)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        with monkeypatch.context() as patch:
            patch.setattr(Path, 'unlink', deny_selected)
            assert remove(client, original['id'], initial['review_version']).status_code == 503
        failed = client.get(url).json()
        assert failed['status'] == 'cleanup_failed' and failed['deletion']['attempts'] == 1
        assert failed['deletion']['error'] and target.exists()
        assert failed['result'] == initial['result']
        assert client.get(url + '/audio').status_code == 410
        assert client.get(url + '/export.txt').status_code == 409
        assert client.get(url + '/revisions').status_code == 409
        assert client.put(url + '/review', json=payload(initial)).status_code == 409
        assert client.post(url + '/process').status_code == 409
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert client.get(url).json()['status'] == 'cleanup_failed'
        assert remove(client, original['id'], initial['review_version']).status_code == 200
        assert not target.exists()


def test_database_purge_failure_rolls_back_history_and_retry_handles_missing_audio(tmp_path):
    original, target = with_audio(tmp_path)
    store = Store(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        with store.connect() as conn:
            conn.execute("CREATE TRIGGER deny_purge BEFORE DELETE ON transcript_revisions BEGIN SELECT RAISE(ABORT, 'simulated disk failure'); END")
        assert remove(client, original['id'], initial['review_version']).status_code == 503
        assert not target.exists()
        with store.connect() as conn:
            assert conn.execute('SELECT COUNT(*) FROM transcript_review_events').fetchone()[0] == 1
            assert conn.execute('SELECT COUNT(*) FROM transcript_revisions').fetchone()[0] == 1
            assert conn.execute('SELECT COUNT(*) FROM recording_tombstones').fetchone()[0] == 0
            conn.execute('DROP TRIGGER deny_purge')
        assert client.get(url).json()['status'] == 'cleanup_failed'
        assert remove(client, original['id'], initial['review_version']).status_code == 200


def test_interrupted_deletion_recovers_to_explicit_retry_without_auto_unlink(tmp_path):
    original, target = with_audio(tmp_path)
    store = Store(tmp_path)
    job = store.get(original['id'])
    job.update(status='deleting', deletion={'requested_at': '2026-10-18', 'attempts': 1, 'error': None})
    store.save(job)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        failed = client.get(f"/api/jobs/{original['id']}").json()
        assert failed['status'] == 'cleanup_failed' and 'interrupted' in failed['deletion']['error']
        assert target.exists()
        assert remove(client, original['id']).status_code == 200


def test_missing_audio_preserves_completed_text_review_and_export(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        job = client.get(url).json()
        assert job['audio_available'] is False
        assert client.get(url + '/audio').status_code == 404
        assert 'Original text' in client.get(url + '/export.txt').text
        saved = client.put(url + '/review', json=payload(job)).json()
        assert saved['current_revision'] == 2
        assert remove(client, original['id'], saved['review_version']).status_code == 200


def test_missing_failed_audio_blocks_provider_retry_without_requests(tmp_path):
    class NeverCallProvider(StubProvider):
        def transcribe(self, *args, **kwargs):
            raise AssertionError('Provider must not be called without audio')
    original = seed(tmp_path, status='failed')
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, NeverCallProvider())) as client:
        assert client.get(url).json()['audio_available'] is False
        assert client.post(url + '/process').status_code == 409
        assert client.get(url).json()['result'] == original['result']
        assert remove(client, original['id']).status_code == 200


def test_retention_has_no_expiry_or_approval_export_trigger(tmp_path):
    original, target = with_audio(tmp_path)
    store = Store(tmp_path)
    job = store.get(original['id'])
    job['created_at'] = '2000-01-01T00:00:00Z'
    store.save(job)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        config = client.get('/api/config').json()
        assert config['retention_policy'] == 'manual_until_deleted' and config['automatic_expiry'] is False
        initial = client.get(url).json()
        approve(client, initial)
        assert client.get(url + '/export.html').status_code == 200
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert target.exists() and client.get(url).json()['status'] == 'approved'


def test_unsafe_storage_reference_does_not_touch_outside_file(tmp_path):
    store_dir = tmp_path / 'store'
    original, target = with_audio(store_dir)
    outside = tmp_path / 'outside.wav'
    outside.write_bytes(b'keep')
    store = Store(store_dir)
    job = store.get(original['id'])
    job['extension'] = '/../outside.wav'
    store.save(job)
    with TestClient(create_app(store_dir, StubProvider())) as client:
        current = client.get(f"/api/jobs/{original['id']}").json()
        assert remove(client, original['id'], current['review_version']).status_code == 503
        assert outside.read_bytes() == b'keep' and target.exists()


def test_unknown_delete_and_browser_preflight(tmp_path):
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert remove(client, str(uuid4())).status_code == 404
        preflight = client.options(f'/api/jobs/{uuid4()}', headers={
            'Origin': 'http://127.0.0.1:5173', 'Access-Control-Request-Method': 'DELETE',
            'Access-Control-Request-Headers': 'Content-Type'})
        assert preflight.status_code == 200 and 'DELETE' in preflight.headers['access-control-allow-methods']
