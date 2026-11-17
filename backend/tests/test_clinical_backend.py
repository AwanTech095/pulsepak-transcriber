from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import threading
import time
from uuid import uuid4

from fastapi.testclient import TestClient
import httpx
import pytest

from main_app.app import create_app
from main_app.clinical_runs import ClinicalRuns
from main_app.clinical_schema import ClinicalDraft
from main_app.clinical_extraction import numbered_source
from main_app.openai_provider import OpenAITranscriber
from main_app.reviews import Reviews
from test_clinical_extraction import completion, fixture
from test_versioned_review import seed
from transcriber.store import Store
from check_main_clinical_extraction import start, watch


def setup(path, approved=True):
    job = seed(path)
    reviews = Reviews(Store(path))
    job = reviews.get(job['id'])
    data, _ = fixture()
    job = reviews.save(job['id'], job['review_version'], 'Synthetic source-language text.', data['source_text'])
    return reviews.approve(job['id'], job['review_version'], job['current_revision']) if approved else job


def body(job, **kwargs):
    return dict(base_version=job['review_version'], revision=job['current_revision'], **kwargs)


def provider(handler, key='fake-clinical-key'):
    return OpenAITranscriber(key, httpx.MockTransport(handler))


def wait(client, url, status):
    for _ in range(250):
        run = client.get(url + '/clinical-extraction').json()
        if run['status'] == status:
            return run
        time.sleep(.01)
    raise AssertionError(run)


def test_approved_snapshot_creates_persistent_draft_without_changing_transcripts(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    data, wire = fixture()
    calls = []

    def handler(request):
        calls.append(request)
        payload = json.loads(request.content)
        assert json.loads(payload['messages'][1]['content']) == numbered_source(data['source_text'])
        assert 'original_text' not in payload['messages'][1]['content']
        assert payload['model'] == 'gpt-4.1-mini'
        located_wire = deepcopy(wire)
        for items in located_wire.values():
            for item in items:
                for span in item['evidence']:
                    start = data['source_text'].index(span['quote'])
                    number = data['source_text'][:start].count('\n') + 1
                    span.clear()
                    span.update(source_line=number)
        return httpx.Response(200, json=completion(located_wire), headers={'x-request-id': 'mock-clinical-request'})

    with TestClient(create_app(tmp_path, provider(handler))) as client:
        assert client.get('/api/config').json()['clinical_extraction_model'] == 'gpt-4.1-mini'
        before = client.get(url).json()
        history = client.get(url + '/revisions').json()
        exported = client.get(url + '/export.txt').content
        assert client.get(url + '/clinical-extraction').json()['status'] == 'not_started'
        assert client.post(url + '/clinical-extraction', json=body(job)).status_code == 200
        run = wait(client, url, 'completed')
        draft = ClinicalDraft.model_validate(run['draft'])
        draft.validate_source(data['source_text'])
        for group, items in draft.content.model_dump().items():
            for actual, expected in zip(items, data['expected_draft']['content'][group], strict=True):
                assert {k: v for k, v in actual.items() if k != 'evidence'} == {k: v for k, v in expected.items() if k != 'evidence'}
                assert all(span['quote'] in data['source_text'] for span in actual['evidence'])
        assert draft.provenance.transcript_revision == job['current_revision']
        assert run['draft_revision'] == 1 and run['stale'] is False
        assert run['clinical_approval_status'] == 'not_reviewed'
        assert run['metadata']['usage']['completion_tokens'] == 200
        assert 'request' not in run
        assert client.get(url).json() == before
        assert client.get(url + '/revisions').json() == history
        # Export time changes on every download; text and approval metadata must not.
        def stable_export(value):
            return [line for line in value.splitlines() if not line.startswith(b'Exported at (UTC):')]
        assert stable_export(client.get(url + '/export.txt').content) == stable_export(exported)
        assert client.post(url + '/clinical-extraction', json=body(job)).json()['run_id'] == run['run_id']
        assert len(calls) == 1
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('Restart must not call the API')))) as client:
        restored = client.get(url + '/clinical-extraction').json()
        assert restored == run
        assert client.get(url + '/clinical-extraction/runs').json()['runs'][0]['input_revision'] == job['current_revision']
        assert client.get(url + f"/clinical-extraction/runs/{run['run_id']}").json() == run


@pytest.mark.parametrize('mode', ['unapproved', 'old_version', 'wrong_revision', 'unsaved_text', 'missing_key', 'too_long'])
def test_invalid_start_is_blocked_without_provider_requests(tmp_path, mode):
    job = setup(tmp_path, approved=mode != 'unapproved')
    if mode == 'too_long':
        reviews = Reviews(Store(tmp_path))
        job = reviews.save(job['id'], job['review_version'], job['corrected_original'], 'x' * 30001)
        job = reviews.approve(job['id'], job['review_version'], job['current_revision'])
    request = body(job)
    if mode == 'old_version':
        request['base_version'] -= 1
    if mode == 'wrong_revision':
        request['revision'] -= 1
    if mode == 'unsaved_text':
        request['english_text'] = 'Unsaved input is forbidden'
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('No request permitted'),
                                                 key='' if mode == 'missing_key' else 'fake-clinical-key'))) as client:
        result = client.post(f"/api/jobs/{job['id']}/clinical-extraction", json=request)
        assert result.status_code == (422 if mode in {'unsaved_text', 'too_long'} else 409)
        assert client.get(f"/api/jobs/{job['id']}/clinical-extraction/runs").json()['runs'] == []


def test_omitted_null_flags_complete_in_one_request_and_persist_audit_with_raw_response(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    wire['medications'][0]['missing_details'] = []
    wire['measurements'][0]['unit'] = None
    wire['measurements'][0]['missing_details'] = []
    raw = completion(wire)
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=raw)

    url = f"/api/jobs/{job['id']}"
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        before = client.get(url).json()
        assert client.post(url + '/clinical-extraction', json=body(job)).status_code == 200
        run = wait(client, url, 'completed')
        assert run['raw_response'] == raw
        assert run['derived_missing_details']
        med = run['draft']['content']['medications'][0]
        assert med['dose'] is None and 'dose' in med['missing_details']
        measurement = run['draft']['content']['measurements'][0]
        assert measurement['unit'] is None and 'unit' in measurement['missing_details']
        assert run['clinical_approval_status'] == 'not_reviewed'
        assert client.get(url).json() == before
        assert client.post(url + '/clinical-extraction', json=body(job)).json()['run_id'] == run['run_id']
        assert len(calls) == 1
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('No restart request')))) as client:
        restored = client.get(url + '/clinical-extraction').json()
        assert restored['derived_missing_details'] == run['derived_missing_details']
        assert restored['raw_response'] == raw


def test_concurrent_starts_share_one_run_and_deletion_waits(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    entered, release = threading.Event(), threading.Event()
    calls = []

    def handler(request):
        calls.append(request)
        entered.set()
        assert release.wait(5)
        return httpx.Response(200, json=completion(wire))

    with TestClient(create_app(tmp_path, provider(handler))) as client:
        try:
            with ThreadPoolExecutor(max_workers=2) as threads:
                results = list(threads.map(lambda _: client.post(url + '/clinical-extraction', json=body(job)), range(2)))
            assert all(result.status_code == 200 for result in results)
            assert results[0].json()['run_id'] == results[1].json()['run_id']
            assert entered.wait(3)
            assert client.request('DELETE', url, json={'confirm': True, 'base_version': job['review_version']}).status_code == 409
        finally:
            release.set()
        wait(client, url, 'completed')
        assert len(calls) == 1


def test_edit_during_processing_retains_old_draft_as_stale(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    entered, release = threading.Event(), threading.Event()

    def handler(request):
        entered.set()
        assert release.wait(5)
        return httpx.Response(200, json=completion(wire))

    with TestClient(create_app(tmp_path, provider(handler))) as client:
        try:
            client.post(url + '/clinical-extraction', json=body(job))
            assert entered.wait(3)
            saved = client.put(url + '/review', json={
                'base_version': job['review_version'], 'original_text': 'Edited source-language text.',
                'english_text': job['corrected_english']}).json()
            assert saved['status'] == 'needs_review'
        finally:
            release.set()
        run = wait(client, url, 'completed')
        assert run['stale'] is True
        assert run['draft']['provenance']['transcript_revision'] == job['current_revision']
        assert client.get(url).json()['current_revision'] == job['current_revision'] + 1
        assert client.post(url + '/clinical-extraction', json=body(saved)).status_code == 409


def test_new_approved_revision_preserves_prior_run_and_draft(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        client.post(url + '/clinical-extraction', json=body(job))
        first = wait(client, url, 'completed')
        saved = client.put(url + '/review', json={'base_version': job['review_version'],
            'original_text': job['corrected_original'] + ' Updated.', 'english_text': job['corrected_english']}).json()
        updated = client.post(url + '/approve', json=body(saved)).json()
        assert client.get(url + '/clinical-extraction').json()['stale'] is True
        client.post(url + '/clinical-extraction', json=body(updated))
        second = wait(client, url, 'completed')
        assert first['run_id'] != second['run_id'] and second['stale'] is False
        historical = client.get(url + f"/clinical-extraction/runs/{first['run_id']}").json()
        assert historical['draft'] == first['draft'] and historical['stale'] is True
        assert len(client.get(url + '/clinical-extraction/runs').json()['runs']) == 2


@pytest.mark.parametrize('mode', ['bad_quote', 'refusal', 'truncation', 'http', 'timeout'])
def test_failed_run_preserves_evidence_and_requires_targeted_retry(tmp_path, mode):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) > 1:
            return httpx.Response(200, json=completion(wire))
        raw = completion(deepcopy(wire))
        if mode == 'bad_quote':
            raw['choices'][0]['message']['content'] = raw['choices'][0]['message']['content'].replace('I do not have diabetes.', 'Unsupported missing quote.')
        elif mode == 'refusal':
            raw['choices'][0]['message']['refusal'] = 'Mock refusal'
        elif mode == 'truncation':
            raw['choices'][0]['finish_reason'] = 'length'
        elif mode == 'http':
            return httpx.Response(429, json={'error': {'message': 'Echo fake-clinical-key'}})
        elif mode == 'timeout':
            raise httpx.ReadTimeout('private debug data', request=request)
        return httpx.Response(200, json=raw)

    with TestClient(create_app(tmp_path, provider(handler))) as client:
        before = client.get(url).json()
        client.post(url + '/clinical-extraction', json=body(job))
        failed = wait(client, url, 'failed')
        assert failed['draft'] is None and 'fake-clinical-key' not in json.dumps(failed)
        assert ('raw_response' in failed) == (mode != 'timeout')
        assert client.post(url + '/clinical-extraction', json=body(job)).status_code == 409
        assert client.post(url + '/clinical-extraction', json=body(job, retry_run_id=str(uuid4()))).status_code == 409
        assert len(calls) == 1
        result = client.post(url + '/clinical-extraction', json=body(job, retry_run_id=failed['run_id']))
        assert result.status_code == 200
        completed = wait(client, url, 'completed')
        # A delayed duplicate retry cannot create another paid attempt.
        assert client.post(url + '/clinical-extraction', json=body(job, retry_run_id=failed['run_id'])).json()['run_id'] == completed['run_id']
        assert len(calls) == 2 and completed['retry_of'] == failed['run_id']
        assert client.get(url).json() == before
        assert client.get(url + f"/clinical-extraction/runs/{failed['run_id']}").json() == {**failed, 'is_latest': False}


def test_old_failed_configuration_allows_explicit_new_generation(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=completion(wire))

    with TestClient(create_app(tmp_path, provider(handler))) as client:
        client.post(url + '/clinical-extraction', json=body(job))
        first = wait(client, url, 'completed')
        with Store(tmp_path, recover=False).connect() as conn:
            row = conn.execute('SELECT payload FROM clinical_extraction_runs WHERE run_id=?', (first['run_id'],)).fetchone()
            old = json.loads(row[0])
            old.update(status='failed', failure_code='evidence_not_found', request_sha256='0' * 64)
            conn.execute('UPDATE clinical_extraction_runs SET payload=? WHERE run_id=?', (json.dumps(old), first['run_id']))
        assert client.get(url + '/clinical-extraction').json()['configuration_current'] is False
        assert len(calls) == 1
        assert client.post(url + '/clinical-extraction', json=body(job, retry_run_id=first['run_id'])).status_code == 409
        assert client.post(url + '/clinical-extraction', json=body(job)).status_code == 200
        current = wait(client, url, 'completed')
        assert current['configuration_current'] is True
        assert current['run_id'] != first['run_id'] and len(calls) == 2
        assert client.post(url + '/clinical-extraction', json=body(job)).json()['run_id'] == current['run_id']
        assert len(calls) == 2


def test_restart_recovers_interrupted_run_without_retry_and_delete_cleans_all_rows(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    # Hold the reservation in the queue without running a worker, simulating a crash.
    class HeldPool:
        def submit(self, *args):
            pass
    store = Store(tmp_path, recover=False)
    clinical = ClinicalRuns(store, Reviews(store), HeldPool(), 'fake-key')
    queued = clinical.start(job['id'], job['review_version'], job['current_revision'])
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('Recovery must not call API')))) as client:
        recovered = client.get(url + '/clinical-extraction').json()
        assert recovered['run_id'] == queued['run_id']
        assert recovered['status'] == 'failed' and recovered['failure_code'] == 'interrupted'
        assert client.request('DELETE', url, json={'confirm': True, 'base_version': job['review_version']}).status_code == 200
        assert client.get(url + '/clinical-extraction').status_code == 404
    with store.connect() as conn:
        for table in ('clinical_extraction_runs', 'clinical_draft_revisions'):
            assert conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] == 0


def test_queued_source_change_cancels_without_request(tmp_path):
    job = setup(tmp_path)
    class HeldPool:
        def submit(self, *args):
            self.call = args
    pool = HeldPool()
    store = Store(tmp_path)
    reviews = Reviews(store)
    clinical = ClinicalRuns(store, reviews, pool, 'fake-key',
                            httpx.MockTransport(lambda _: pytest.fail('Cancelled input must not be sent')))
    queued = clinical.start(job['id'], job['review_version'], job['current_revision'])
    reviews.save(job['id'], job['review_version'], job['corrected_original'], 'Changed English.')
    pool.call[0](*pool.call[1:])
    run = clinical.get(job['id'], queued['run_id'])
    assert run['status'] == 'cancelled' and run['stale'] is True and run['draft'] is None


def test_successful_delete_purges_completed_draft_and_raw_evidence(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        client.post(url + '/clinical-extraction', json=body(job))
        wait(client, url, 'completed')
        assert client.request('DELETE', url, json={'confirm': True, 'base_version': job['review_version']}).status_code == 200
    with Store(tmp_path).connect() as conn:
        assert conn.execute('SELECT COUNT(*) FROM clinical_draft_revisions').fetchone()[0] == 0
        assert conn.execute('SELECT COUNT(*) FROM clinical_extraction_runs').fetchone()[0] == 0


def test_delayed_duplicate_retry_does_not_retry_a_second_failure(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(429, json={'error': {'message': 'mock quota'}})
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        client.post(url + '/clinical-extraction', json=body(job))
        first = wait(client, url, 'failed')
        client.post(url + '/clinical-extraction', json=body(job, retry_run_id=first['run_id']))
        second = wait(client, url, 'failed')
        assert first['run_id'] != second['run_id']
        duplicate = client.post(url + '/clinical-extraction', json=body(job, retry_run_id=first['run_id']))
        assert duplicate.json()['run_id'] == second['run_id'] and len(calls) == 2


def test_backend_helper_can_start_then_resume_read_only_and_render_review(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=completion(wire))
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        directory = tmp_path / 'helper-output'
        metadata = start(client, job['id'], directory)
        assert watch(client, directory, metadata, 3) == 0
        html = (directory / 'review.html').read_text(encoding='utf-8')
        assert 'Backend draft from approved transcript revision' in html
        assert 'File input approval has not been verified' not in html
        assert (directory / 'clinical-draft.json').is_file()
        assert len(calls) == 1
        # Also recover the uncertain-start case using reads only.
        metadata.pop('run_id')
        assert watch(client, directory, metadata, 3) == 0
        assert len(calls) == 1


def test_backend_helper_never_auto_approves_an_unapproved_transcript(tmp_path):
    job = setup(tmp_path, approved=False)
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('Unapproved input cannot call API')))) as client:
        with pytest.raises(ValueError, match='approve both transcripts'):
            start(client, job['id'], tmp_path / 'helper-output')
        assert client.get(f"/api/jobs/{job['id']}").json()['status'] == 'needs_review'
        assert not (tmp_path / 'helper-output').exists()


def test_worker_stopping_retains_failed_reservation_without_paid_request(tmp_path):
    job = setup(tmp_path)
    class StoppedPool:
        def submit(self, *args):
            raise RuntimeError('executor stopping')
    store = Store(tmp_path)
    clinical = ClinicalRuns(store, Reviews(store), StoppedPool(), 'fake-key',
                            httpx.MockTransport(lambda _: pytest.fail('No scheduling means no request')))
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as caught:
        clinical.start(job['id'], job['review_version'], job['current_revision'])
    assert caught.value.status_code == 503
    assert clinical.get(job['id'])['failure_code'] == 'not_scheduled'


def test_saved_snapshot_hash_mismatch_blocks_start(tmp_path):
    job = setup(tmp_path)
    with Store(tmp_path).connect() as conn:
        conn.execute('UPDATE transcript_revisions SET content_sha256=? WHERE job_id=? AND revision=?',
                     ('corrupt-hash', job['id'], job['current_revision']))
    with TestClient(create_app(tmp_path, provider(lambda _: pytest.fail('Corrupt snapshot cannot be sent')))) as client:
        response = client.post(f"/api/jobs/{job['id']}/clinical-extraction", json=body(job))
        assert response.status_code == 409


def test_run_detail_is_scoped_to_its_recording(tmp_path):
    job = setup(tmp_path)
    url = f"/api/jobs/{job['id']}"
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        client.post(url + '/clinical-extraction', json=body(job))
        run = wait(client, url, 'completed')
        second = setup(tmp_path)
        assert client.get(f"/api/jobs/{second['id']}/clinical-extraction/runs/{run['run_id']}").status_code == 404
