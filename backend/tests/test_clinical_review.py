from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import threading

from fastapi.testclient import TestClient
import httpx
import pytest

from main_app.app import create_app
from test_clinical_backend import body, completion, fixture, provider, setup, wait
from transcriber.store import Store
from main_app import fhir


def review_body(job, run, content=None):
    return {'base_version': run['review_version'], 'transcript_base_version': job['review_version'],
            'content': deepcopy(run['draft']['content']) if content is None else content}


def approve_body(job, run, revision=None):
    return {'base_version': run['review_version'], 'transcript_base_version': job['review_version'],
            'revision': run['draft_revision'] if revision is None else revision}


def begin(client, job):
    url = f"/api/jobs/{job['id']}"
    client.post(url + '/clinical-extraction', json=body(job)).raise_for_status()
    run = wait(client, url, 'completed')
    return url, url + f"/clinical-extraction/runs/{run['run_id']}", run


def test_fhir_publication_checks_approval_and_reuses_observation(tmp_path, monkeypatch):
    import json

    job = setup(tmp_path)
    _, wire = fixture()
    observations = {}
    calls = []

    def fhir_server(request):
        calls.append(request)
        path = request.url.path
        if path == '/fhir/metadata':
            return httpx.Response(200, json={'fhirVersion': '4.0.1', 'rest': [{'resource': [
                {'type': 'Observation', 'conditionalCreate': True}]}]})
        if path.startswith('/fhir/Patient/'):
            return httpx.Response(200, json={'resourceType': 'Patient', 'id': path.rsplit('/', 1)[1]})
        if path == '/fhir/Encounter/visit':
            return httpx.Response(200, json={'resourceType': 'Encounter', 'id': 'visit',
                                             'subject': {'reference': 'Patient/person'}})
        if path == '/fhir/Observation/$validate':
            assert json.loads(request.content)['component'][0]['valueQuantity']['value'] == 120
            return httpx.Response(200, json={'resourceType': 'OperationOutcome', 'issue': []})
        assert path == '/fhir/Observation'
        key = request.headers['If-None-Exist']
        created = key not in observations
        saved = observations.setdefault(key, {**json.loads(request.content), 'id': 'bp'})
        return httpx.Response(201 if created else 200, json=saved)

    monkeypatch.setenv('PULSEPAK_FHIR_URL', 'http://127.0.0.1:8080/fhir')
    monkeypatch.setattr(fhir, 'Client', lambda **kwargs:
                        httpx.Client(transport=httpx.MockTransport(fhir_server), **kwargs))
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        _, run_url, run = begin(client, job)
        content = deepcopy(run['draft']['content'])
        content['measurements'] = [{
            'name': 'Blood pressure', 'value': '120/80', 'unit': 'mmHg', 'source': 'clinician_stated',
            'assertion': 'present', 'context': None, 'missing_details': [],
            'evidence': content['medical_history'][0]['evidence'],
        }]
        saved = client.put(run_url + '/review', json=review_body(job, run, content)).raise_for_status().json()
        publication_url = run_url + '/fhir'
        target = {'patient_id': 'person', 'encounter_id': 'visit'}
        assert client.post(publication_url, json={**approve_body(job, saved), **target}).status_code == 409
        assert calls == []
        approved = client.post(run_url + '/approve', json=approve_body(job, saved)).raise_for_status().json()
        payload = {**approve_body(job, approved), **target}
        assert client.post(publication_url, json={**payload, 'patient_id': 'other'}).status_code == 422
        assert not observations
        assert client.post(publication_url, json=payload).json() == {'observation_id': 'bp', 'created': True}
        assert client.post(publication_url, json=payload).json() == {'observation_id': 'bp', 'created': False}
        assert len(observations) == 1


def test_saved_edits_approval_and_restart_preserve_raw_and_history(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=completion(wire))
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url, run_url, initial = begin(client, job)
        job_before = client.get(url).json()
        approved = client.post(run_url + '/approve', json=approve_body(job, initial)).json()
        assert approved['approved_revision'] == 1 and approved['approved_at']
        unchanged = client.put(run_url + '/review', json=review_body(job, approved)).json()
        assert unchanged == approved  # No-op saves preserve exact-version approval.
        content = deepcopy(initial['draft']['content'])
        content['patient_information'][0]['value'] = 'Age: 60 years'
        saved = client.put(run_url + '/review', json=review_body(job, approved, content)).json()
        assert saved['draft_revision'] == 2 and saved['review_version'] > approved['review_version']
        assert saved['approved_revision'] is None and saved['approved_at'] is None
        assert saved['raw_response'] == initial['raw_response']
        assert client.post(run_url + '/approve', json=approve_body(job, saved, revision=1)).status_code == 409
        final = client.post(run_url + '/approve', json=approve_body(job, saved)).json()
        assert final['clinical_approval_status'] == 'approved' and final['approved_revision'] == 2
        history = client.get(run_url + '/revisions').json()
        assert [item['revision'] for item in history['revisions']] == [1, 2]
        assert history['revisions'][0]['draft'] == initial['draft']
        assert history['revisions'][1]['origin'] == 'reviewer'
        assert [item['event'] for item in history['events']] == ['draft_created', 'approved', 'approval_invalidated', 'revision_saved', 'approved']
        assert client.get(url).json() == job_before and len(calls) == 1
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('No paid call on restart')))) as client:
        assert client.get(run_url).json() == final
        assert client.get(run_url + '/revisions').json() == history


def test_source_edit_atomically_invalidates_clinical_approval(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        url, run_url, run = begin(client, job)
        approved = client.post(run_url + '/approve', json=approve_body(job, run)).json()
        changed = client.put(url + '/review', json={'base_version': job['review_version'],
            'original_text': job['corrected_original'] + ' Source correction.', 'english_text': job['corrected_english']}).json()
        # Verify invalidation was persisted by transcript save, before any clinical GET.
        with Store(tmp_path).connect() as conn:
            import json
            state = json.loads(conn.execute('SELECT payload FROM clinical_reviews WHERE run_id=?', (run['run_id'],)).fetchone()[0])
            assert state['approved_revision'] is None and state['approved_at'] is None
        reapproved = client.post(url + '/approve', json=body(changed)).json()
        stale = client.get(run_url).json()
        assert stale['stale'] and stale['approved_revision'] is None
        assert client.post(run_url + '/approve', json=approve_body(reapproved, stale)).status_code == 409
        assert client.put(run_url + '/review', json=review_body(reapproved, stale)).status_code == 409
        history = client.get(run_url + '/revisions').json()
        assert any(e['event'] == 'approved' for e in history['events'])
        assert history['events'][-1]['event'] == 'input_approval_invalidated'
        assert history['revisions'][0]['draft'] == run['draft']
        assert approved['draft_revision'] == 1


@pytest.mark.parametrize('mode', ['quote', 'offset', 'blank_value', 'missing_flags', 'stale_version', 'stale_transcript', 'extra'])
def test_invalid_or_stale_edits_leave_saved_draft_unchanged(tmp_path, mode):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        _, run_url, run = begin(client, job)
        request = review_body(job, run)
        if mode == 'quote':
            request['content']['medical_history'][0]['evidence'][0]['quote'] = 'Unsupported'
        elif mode == 'offset':
            request['content']['medical_history'][0]['evidence'][0]['start'] += 1
        elif mode == 'missing_flags':
            request['content']['medications'][0]['missing_details'] = []
        elif mode == 'blank_value':
            request['content']['medical_history'][0]['value'] = '   '
        elif mode == 'stale_version':
            approved = client.post(run_url + '/approve', json=approve_body(job, run)).json()
            assert approved['review_version'] != run['review_version']
            run = approved
        elif mode == 'stale_transcript':
            request['transcript_base_version'] -= 1
        else:
            request['draft_status'] = 'approved'
        assert client.put(run_url + '/review', json=request).status_code == (409 if mode.startswith('stale') else 422)
        assert client.get(run_url).json() == run


def test_concurrent_review_saves_have_one_winner(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        _, run_url, run = begin(client, job)
        barrier = threading.Barrier(2)
        def save(number):
            request = review_body(job, run)
            request['content']['patient_information'][0]['value'] = f'Age 60 years, correction {number}'
            barrier.wait()
            return client.put(run_url + '/review', json=request)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(save, [1, 2]))
        assert sorted(result.status_code for result in results) == [200, 409]
        assert len(client.get(run_url + '/revisions').json()['revisions']) == 2


def test_new_input_run_has_no_inherited_clinical_approval_and_deletion_purges_reviews(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        url, run_url, run = begin(client, job)
        client.post(run_url + '/approve', json=approve_body(job, run)).raise_for_status()
        changed = client.put(url + '/review', json={'base_version': job['review_version'],
            'original_text': job['corrected_original'], 'english_text': job['corrected_english'] + '\nAdditional context.'}).json()
        updated = client.post(url + '/approve', json=body(changed)).json()
        _, new_url, new_run = begin(client, updated)
        assert new_run['run_id'] != run['run_id'] and new_run['approved_revision'] is None
        assert client.post(run_url + '/approve', json=approve_body(updated, run)).status_code == 409
        assert client.get(run_url + '/revisions').json()['events'][-1]['event'] == 'input_approval_invalidated'
        assert client.get(new_url + '/revisions').json()['events'][0]['event'] == 'draft_created'
        assert client.request('DELETE', url, json={'confirm': True, 'base_version': updated['review_version']}).status_code == 200
    with Store(tmp_path).connect() as conn:
        for table in ('clinical_reviews', 'clinical_review_events', 'clinical_draft_revisions', 'clinical_extraction_runs'):
            assert conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0


def test_pre_review_milestone_draft_is_imported_once_without_approval(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        _, run_url, run = begin(client, job)
    with Store(tmp_path).connect() as conn:
        conn.execute('DELETE FROM clinical_reviews')
        conn.execute('DELETE FROM clinical_review_events')
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('Migration must not call API')))) as client:
        restored = client.get(run_url).json()
        assert restored['draft'] == run['draft'] and restored['review_version'] == 1
        assert restored['approved_revision'] is None
        client.get(run_url)
        assert len(client.get(run_url + '/revisions').json()['events']) == 1
