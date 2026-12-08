from copy import deepcopy

from fastapi.testclient import TestClient
from fastapi import HTTPException
import httpx

from main_app import fhir
from main_app import fhir_publication
from main_app.app import create_app
from main_app.fhir_mapping import map_draft
from test_clinical_backend import completion, fixture, provider, setup
from test_clinical_review import approve_body, begin
from transcriber.store import Store


def test_report_mapping_preserves_negation_and_separates_prescriptions():
    source, _ = fixture('plan')
    content = deepcopy(source['expected_draft']['content'])
    reviewed = content['stated_assessments'][0]
    content['stated_assessments'] += [
        {**reviewed, 'field': 'diagnosis', 'value': 'Explicit diagnosis'},
        {**reviewed, 'field': 'diagnosis', 'value': 'Uncertain diagnosis', 'assertion': 'uncertain'},
    ]
    content['presenting_complaints'][0].update(assertion='denied', value='No sore throat')
    content['medications'] += [
        {**content['medications'][0], 'use': 'reported_history'},
        {**content['medications'][0], 'dose': None},
    ]
    mapped = map_draft(content, 'person', 'visit')
    resources = [item['resource'] for item in mapped if item['resource']]
    assert {resource['resourceType'] for resource in resources} == {
        'Observation', 'Condition', 'MedicationRequest', 'CarePlan',
    }
    assert len([r for r in resources if r['resourceType'] == 'MedicationRequest']) == 1
    assert len([r for r in resources if r['resourceType'] == 'Condition']) == 1
    assert resources[0]['valueString'] == 'No sore throat'
    assert resources[0]['interpretation'] == [{'text': 'Denied'}]
    assert any(item['severity'] == 'error' and item['section'] == 'medications' for item in mapped)
    assert all(r['subject']['reference'] == 'Patient/person' and r['encounter']['reference'] == 'Encounter/visit'
               for r in resources)


def test_preapproval_preview_validates_saved_version_and_never_publishes(tmp_path, monkeypatch):
    job = setup(tmp_path)
    _, wire = fixture()
    requests = []

    def server(request):
        requests.append(request)
        path = request.url.path
        if path == '/fhir/metadata':
            return httpx.Response(200, json={'fhirVersion': '4.0.1'})
        if path == '/fhir/Patient/person':
            return httpx.Response(200, json={'resourceType': 'Patient', 'id': 'person'})
        if path == '/fhir/Encounter/visit':
            return httpx.Response(200, json={'resourceType': 'Encounter', 'id': 'visit',
                                             'subject': {'reference': 'Patient/person'}})
        assert request.method == 'POST' and path.endswith('/$validate')
        return httpx.Response(200, json={'resourceType': 'OperationOutcome', 'issue': [
            {'severity': 'warning', 'diagnostics': 'Synthetic validation warning'},
        ]})

    monkeypatch.setenv('PULSEPAK_FHIR_URL', 'http://127.0.0.1:8080/fhir')
    monkeypatch.setattr(fhir, 'Client', lambda **kwargs:
                        httpx.Client(transport=httpx.MockTransport(server), **kwargs))
    with TestClient(create_app(tmp_path, provider(lambda _: httpx.Response(200, json=completion(wire))))) as client:
        _, run_url, run = begin(client, job)
        assert run['approved_revision'] is None
        payload = {**approve_body(job, run), 'patient_id': 'person', 'encounter_id': 'visit'}
        url = run_url + '/fhir/preview'
        assert client.post(url, json={**payload, 'base_version': payload['base_version'] + 1}).status_code == 409
        assert not requests
        preview = client.post(url, json=payload).raise_for_status().json()
        assert any(item.get('validation') == [{'severity': 'warning', 'detail': 'Synthetic validation warning'}]
                   for item in preview['items'])
        assert client.get(run_url).json()['approved_revision'] is None


def test_full_publication_requires_validated_approval_and_persists_retry_state(tmp_path, monkeypatch):
    job = setup(tmp_path)
    _, wire = fixture()
    attempts = []
    monkeypatch.setenv('PULSEPAK_FHIR_SYNTHETIC_PRACTITIONER', 'doctor-demo')
    monkeypatch.setattr(fhir_publication, 'validated_resources', lambda *_: [{'resourceType': 'Observation'}])

    def publish(key, approval, _):
        assert approval['patient'] == 'person' and approval['encounter'] == 'visit'
        assert approval['practitioner'] == 'doctor-demo'
        attempts.append(key)
        if len(attempts) == 1:
            raise HTTPException(502, 'Synthetic network interruption')
        return {'resources': ['Observation/result', 'Provenance/approval'], 'created': True}

    monkeypatch.setattr(fhir_publication, 'publish_transaction', publish)
    transport = provider(lambda _: httpx.Response(200, json=completion(wire)))
    with TestClient(create_app(tmp_path, transport)) as client:
        _, run_url, run = begin(client, job)
        old = approve_body(job, run)
        url = f'{run_url}/fhir'
        assert client.post(url + '/publish', json=old).status_code == 409
        payload = {**old, 'patient_id': 'person', 'encounter_id': 'visit'}
        approval = client.post(url + '/approve', json=payload).raise_for_status().json()
        assert client.post(url + '/publish', json=old).status_code == 409
        version = approve_body(job, approval)
        assert client.post(url + '/publish', json=version).status_code == 502
        assert client.get(run_url).json()['fhir_publication']['status'] == 'failed'
        assert client.post(url + '/approve', json={**payload, **version, 'patient_id': 'other'}).status_code == 409

    with TestClient(create_app(tmp_path, transport)) as client:
        assert client.get(run_url).json()['fhir_publication']['status'] == 'failed'
        receipt = client.post(url + '/publish', json=version).raise_for_status().json()
        assert receipt['created'] and receipt['status'] == 'succeeded'
        repeat = client.post(url + '/publish', json=version).raise_for_status().json()
        assert repeat == {**receipt, 'created': False}
        assert len(attempts) == 2 and attempts[0] == attempts[1]


def test_automatic_workflow_links_visit_and_replays_original_approval_request(tmp_path, monkeypatch):
    job = setup(tmp_path)
    _, wire = fixture()
    encounters = []
    monkeypatch.setenv('PULSEPAK_FHIR_SYNTHETIC_PRACTITIONER', 'doctor-demo')
    monkeypatch.setenv('PULSEPAK_FHIR_SYNTHETIC_PATIENT', 'person')

    def encounter(job_id, patient):
        encounters.append((job_id, patient))
        return 'visit'

    monkeypatch.setattr(fhir_publication, 'ensure_synthetic_encounter', encounter)
    monkeypatch.setattr(fhir_publication, 'validated_resources', lambda *_: [{'resourceType': 'Observation'}])
    monkeypatch.setattr(fhir_publication, 'publish_transaction',
                        lambda *_: {'resources': ['Observation/result'], 'created': True})
    transport = provider(lambda _: httpx.Response(200, json=completion(wire)))
    with TestClient(create_app(tmp_path, transport)) as client:
        _, run_url, run = begin(client, job)
        assert run['fhir_automatic'] is True
        body = approve_body(job, run)
        url = run_url + '/fhir/automatic'
        assert client.post(url, json={**body, 'base_version': body['base_version'] + 1}).status_code == 409
        assert not encounters
        assert client.post(url, json=body).raise_for_status().json()['created'] is True
        assert client.post(url, json=body).raise_for_status().json()['created'] is False
        assert encounters == [(job['id'], 'person')]
        publication = client.get(run_url).json()['fhir_publication']
        assert publication == {'patient_id': 'person', 'encounter_id': 'visit', 'status': 'succeeded',
                               'resources': ['Observation/result']}


def test_automatic_publication_uses_patient_and_visit_bound_before_recording(tmp_path, monkeypatch):
    job = setup(tmp_path)
    job['consultation'] = {'patient_id': 'selected-patient', 'encounter_id': 'selected-visit'}
    Store(tmp_path).save(job)
    _, wire = fixture()
    monkeypatch.setenv('PULSEPAK_FHIR_SYNTHETIC_PRACTITIONER', 'doctor-demo')
    monkeypatch.setenv('PULSEPAK_FHIR_SYNTHETIC_PATIENT', 'demo-default')

    def validate(_, patient, encounter, practitioner):
        assert (patient, encounter, practitioner) == ('selected-patient', 'selected-visit', 'doctor-demo')
        return [{'resourceType': 'Observation'}]

    monkeypatch.setattr(fhir_publication, 'validated_resources', validate)
    monkeypatch.setattr(fhir_publication, 'publish_transaction',
                        lambda *_: {'resources': ['Observation/result'], 'created': True})
    transport = provider(lambda _: httpx.Response(200, json=completion(wire)))
    with TestClient(create_app(tmp_path, transport)) as client:
        _, run_url, run = begin(client, job)
        payload = approve_body(job, run)
        wrong_visit = {**payload, 'patient_id': 'demo-default', 'encounter_id': 'other'}
        assert client.post(run_url + '/fhir/approve', json=wrong_visit).status_code == 409
        client.post(run_url + '/fhir/automatic', json=payload).raise_for_status()
        publication = client.get(run_url).json()['fhir_publication']
        assert publication['patient_id'] == 'selected-patient'
        assert publication['encounter_id'] == 'selected-visit'
