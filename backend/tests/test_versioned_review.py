from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
from threading import Barrier
from uuid import uuid4

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest

from main_app.app import create_app
from main_app.reviews import Reviews
from test_main_app import StubProvider
from transcriber.store import Store


def seed(path, status='needs_review'):
    store = Store(path)
    job = {'id': str(uuid4()), 'filename': 'sample.wav', 'extension': '.wav',
           'status': status, 'audio_seconds': 1, 'language': 'ur',
           'created_at': '2026-10-18T12:00:00Z', 'error': None,
           'corrected_original': 'اصل متن', 'corrected_english': 'Original text',
           'approved_at': '2026-10-18T12:30:00Z' if status == 'approved' else None,
           'result': {'original_text': 'اصل متن', 'english_text': 'Original text',
                      'provider_outputs': {'transcription': {'raw_response': {'text': 'اصل متن'}}}}}
    store.save(job)
    return job


def payload(job, original='درست متن', english='Corrected text'):
    return {'base_version': job['review_version'], 'original_text': original, 'english_text': english}


def approve(client, job):
    return client.post(f"/api/jobs/{job['id']}/approve", json={
        'base_version': job['review_version'], 'revision': job['current_revision']})


def test_revisions_approval_invalidation_raw_preservation_and_restart(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        assert initial['current_revision'] == initial['review_version'] == 1
        saved = client.put(url + '/review', json=payload(initial)).json()
        assert saved['current_revision'] == saved['review_version'] == 2
        approved = approve(client, saved).json()
        assert approved['approved_revision'] == 2 and approved['review_version'] == 3
        assert approved['approved_at'] and approved['status'] == 'approved'
        edited = client.put(url + '/review', json=payload(approved, english='Another correction')).json()
        assert edited['current_revision'] == 3 and edited['review_version'] == 4
        assert edited['status'] == 'needs_review'
        assert edited['approved_revision'] is None and edited['approved_at'] is None
        assert edited['result'] == original['result']
        history = client.get(url + '/revisions').json()
        assert [r['revision'] for r in history['revisions']] == [1, 2, 3]
        assert history['revisions'][0]['original_text'] == original['corrected_original']
        assert history['revisions'][1]['english_text'] == 'Corrected text'
        assert [(e['event'], e['revision']) for e in history['events']] == [
            ('baseline_created', 1), ('revision_saved', 2), ('approved', 2),
            ('approval_invalidated', 2), ('revision_saved', 3)]
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        assert client.get(url).json() == edited
        assert client.get(url + '/revisions').json() == history


def test_stale_edit_and_stale_approval_cannot_overwrite_new_revision(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        saved = client.put(url + '/review', json=payload(initial)).json()
        assert client.put(url + '/review', json=payload(initial, english='Stale overwrite')).status_code == 409
        assert approve(client, initial).status_code == 409
        assert client.get(url).json() == saved
        # Even with a fresh concurrency token, an older content revision is rejected.
        assert client.post(url + '/approve', json={
            'base_version': saved['review_version'], 'revision': 1}).status_code == 409
        assert len(client.get(url + '/revisions').json()['revisions']) == 2


def test_saving_and_approving_are_separate_unchanged_saves_keep_approval(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        # Reject the old combined endpoint contract instead of silently ignoring approval.
        assert client.put(url + '/review', json={**payload(initial), 'approved': True}).status_code == 422
        assert client.get(url).json() == initial
        approved = approve(client, initial).json()
        noop = client.put(url + '/review', json=payload(approved, original['corrected_original'], original['corrected_english'])).json()
        assert noop == approved
        assert approve(client, approved).json() == approved
        assert len(client.get(url + '/revisions').json()['events']) == 2
        # An old editor cannot save after approval even when its text is unchanged.
        assert client.put(url + '/review', json=payload(initial)).status_code == 409


@pytest.mark.parametrize('token', [None, 0, -1, True, '1'])
def test_missing_or_invalid_version_rejected(tmp_path, token):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        body = payload(initial)
        if token is None:
            body.pop('base_version')
        else:
            body['base_version'] = token
        assert client.put(url + '/review', json=body).status_code == 422
        assert client.get(url).json() == initial


def test_empty_draft_cannot_be_approved(tmp_path):
    original = seed(tmp_path)
    url = f"/api/jobs/{original['id']}"
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        initial = client.get(url).json()
        empty = client.put(url + '/review', json=payload(initial, english='  ')).json()
        assert empty['current_revision'] == 2
        assert approve(client, empty).status_code == 422
        assert client.get(url).json()['approved_revision'] is None


def test_legacy_snapshot_is_preserved_but_unversioned_approval_requires_review(tmp_path):
    original = seed(tmp_path, status='approved')
    original['corrected_original'] = 'Earlier manual correction'
    Store(tmp_path).save(original)
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        url = f"/api/jobs/{original['id']}"
        job = client.get(url).json()
        assert job['legacy_approved_at'] == original['approved_at']
        assert job['status'] == 'needs_review' and job['approved_revision'] is None
        assert job['corrected_original'] == original['corrected_original']
        assert job['result'] == original['result']
        assert 'unversioned' in job['review_notice']
        client.get(url)
        assert len(client.get(url + '/revisions').json()['revisions']) == 1
        renewed = approve(client, job).json()
        assert renewed['approved_revision'] == 1 and 'review_notice' not in renewed
        assert renewed['legacy_approved_at'] == original['approved_at']


def test_two_connections_racing_same_base_have_one_winner(tmp_path):
    original = seed(tmp_path)
    first, second = Reviews(Store(tmp_path)), Reviews(Store(tmp_path))
    job = first.get(original['id'])
    barrier = Barrier(2)
    def edit(service, text):
        barrier.wait()
        try:
            return service.save(original['id'], job['review_version'], text, 'English')['corrected_original']
        except HTTPException as exc:
            assert exc.status_code == 409
            return 'conflict'
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(edit, first, 'First')
        b = pool.submit(edit, second, 'Second')
        results = [a.result(), b.result()]
    assert results.count('conflict') == 1
    assert len(first.history(original['id'])['revisions']) == 2


def test_transaction_failure_does_not_partially_save_revision_or_invalidation(tmp_path, monkeypatch):
    original = seed(tmp_path)
    service = Reviews(Store(tmp_path))
    initial = service.get(original['id'])
    approved = service.approve(original['id'], initial['review_version'], initial['current_revision'])
    history = deepcopy(service.history(original['id']))
    def fail(*args):
        raise RuntimeError('simulated disk write failure')
    monkeypatch.setattr(service, '_snapshot', fail)
    with pytest.raises(RuntimeError):
        service.save(original['id'], approved['review_version'], 'New text', 'New English')
    assert service.get(original['id']) == approved
    assert service.history(original['id']) == history


def test_incomplete_jobs_and_unknown_ids_cannot_be_reviewed(tmp_path):
    original = seed(tmp_path, status='failed')
    with TestClient(create_app(tmp_path, StubProvider())) as client:
        url = f"/api/jobs/{original['id']}"
        assert client.put(url + '/review', json={'base_version': 1, 'original_text': 'x', 'english_text': 'y'}).status_code == 409
        assert client.get(url + '/revisions').status_code == 409
        assert client.get(f'/api/jobs/{uuid4()}/revisions').status_code == 404
