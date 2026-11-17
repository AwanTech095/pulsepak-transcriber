from copy import deepcopy
import hashlib
from io import BytesIO
import json
from uuid import uuid4
from zipfile import ZipFile

from fastapi.testclient import TestClient
import httpx

from main_app.app import create_app
from test_clinical_backend import setup, provider, body, wait, fixture, completion
from test_clinical_review import review_body
from transcriber.store import Store


def files(response):
    assert response.status_code == 200
    assert response.headers['cache-control'] == 'no-store'
    with ZipFile(BytesIO(response.content)) as bundle:
        return {name: bundle.read(name) for name in bundle.namelist()}


def test_exports_preserve_initial_revision_exact_input_metadata_and_no_extra_requests(tmp_path):
    job = setup(tmp_path)
    source = fixture()[0]['source_text']
    _, wire = fixture()
    raw = completion(wire)
    calls = []
    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=raw, headers={'x-request-id': 'synthetic-export'})
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f"/api/jobs/{job['id']}"
        client.post(url+'/clinical-extraction', json=body(job)).raise_for_status()
        run = wait(client, url, 'completed')
        endpoint = url+f"/clinical-extraction/runs/{run['run_id']}"
        initial = deepcopy(run['draft'])
        edited = deepcopy(initial['content'])
        edited['patient_information'][0]['value'] = 'Reviewer changed value'
        saved = client.put(endpoint+'/review', json=review_body(job, run, edited)).json()
        assert saved['draft_revision'] == 2
        before = client.get(url).json()
        history = client.get(endpoint+'/revisions').json()
        response = client.get(endpoint+'/export.json')
        assert response.status_code == 200 and response.json() == initial
        assert response.headers['cache-control'] == 'no-store'
        assert 'attachment;' in response.headers['content-disposition']
        bundle = files(client.get(endpoint+'/experiment.zip'))
        assert bundle['approved_english.txt'] == source.encode('utf-8')
        assert json.loads(bundle['raw_extraction.json']) == initial
        assert json.loads(bundle['raw_provider_response.json']) == raw
        meta = json.loads(bundle['extraction_meta.json'])
        assert meta['transcript_revision'] == job['current_revision']
        assert meta['initial_clinical_revision'] == 1
        assert meta['latest_saved_clinical_revision'] == 2
        assert meta['english_sha256'] == hashlib.sha256(bundle['approved_english.txt']).hexdigest()
        assert meta['raw_extraction_sha256'] == hashlib.sha256(bundle['raw_extraction.json']).hexdigest()
        assert meta['raw_provider_response_sha256'] == hashlib.sha256(bundle['raw_provider_response.json']).hexdigest()
        assert meta['provider_metadata']['usage'] == raw['usage']
        assert isinstance(meta['provider_metadata']['request_seconds'], float)
        assert meta['request_configuration']['temperature'] == 0
        assert meta['model'] == 'gpt-4.1-mini'
        assert meta['system_prompt']
        assert meta['failed_attempt_count'] == 0
        assert client.get(url).json() == before
        assert client.get(endpoint+'/revisions').json() == history
        assert len(calls) == 1
        assert b'fake-clinical-key' not in b''.join(bundle.values())
        # Historical input still exports its own immutable snapshot after source edits.
        changed = client.put(url+'/review', json={'base_version': job['review_version'],
            'original_text': job['corrected_original'], 'english_text': source+' Changed input.'})
        changed.raise_for_status()
        old = files(client.get(endpoint+'/experiment.zip'))
        assert old['approved_english.txt'] == source.encode('utf-8')
        assert json.loads(old['extraction_meta.json'])['input_is_current'] is False
        assert len(calls) == 1


def test_failed_experiment_exports_failure_and_retry_chain_without_inventing_a_draft(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    responses = [httpx.Response(200, json={'choices': []}), httpx.Response(200, json=completion(wire))]
    calls = []
    def handler(request):
        calls.append(request)
        return responses[len(calls)-1]
    with TestClient(create_app(tmp_path, provider(handler))) as client:
        url = f"/api/jobs/{job['id']}"
        client.post(url+'/clinical-extraction', json=body(job)).raise_for_status()
        failed = wait(client, url, 'failed')
        endpoint = url+f"/clinical-extraction/runs/{failed['run_id']}"
        assert client.get(endpoint+'/export.json').status_code == 409
        bundle = files(client.get(endpoint+'/experiment.zip'))
        assert 'raw_extraction.json' not in bundle
        assert json.loads(bundle['extraction_meta.json'])['status'] == 'failed'
        assert 'raw_provider_response.json' in bundle
        client.post(url+'/clinical-extraction', json=body(job, retry_run_id=failed['run_id'])).raise_for_status()
        success = wait(client, url, 'completed')
        result = files(client.get(url+f"/clinical-extraction/runs/{success['run_id']}/experiment.zip"))
        meta = json.loads(result['extraction_meta.json'])
        assert meta['failed_attempt_count'] == 1
        assert [r['status'] for r in meta['attempts_same_approved_input']] == ['failed', 'completed']
        assert meta['attempts_same_approved_input'][1]['retry_of'] == failed['run_id']
        other = setup(tmp_path)
        assert client.get(f"/api/jobs/{other['id']}/clinical-extraction/runs/{success['run_id']}/experiment.zip").status_code == 404
        assert client.get(url+f"/clinical-extraction/runs/{uuid4()}/export.json").status_code == 404
        assert len(calls) == 2


def test_export_refuses_corrupted_approved_input_without_touching_run(tmp_path):
    job = setup(tmp_path)
    _, wire = fixture()
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        url = f"/api/jobs/{job['id']}"
        client.post(url+'/clinical-extraction', json=body(job)).raise_for_status()
        run = wait(client, url, 'completed')
        with Store(tmp_path).connect() as conn:
            row = conn.execute('SELECT payload FROM clinical_extraction_runs WHERE run_id=?', (run['run_id'],)).fetchone()
            corrupt = json.loads(row[0])
            corrupt['input_snapshot']['english_text'] += ' tampered'
            conn.execute('UPDATE clinical_extraction_runs SET payload=? WHERE run_id=?', (json.dumps(corrupt),run['run_id']))
        endpoint = url+f"/clinical-extraction/runs/{run['run_id']}"
        assert client.get(endpoint+'/export.json').status_code == 409
        assert client.get(endpoint+'/experiment.zip').status_code == 409
