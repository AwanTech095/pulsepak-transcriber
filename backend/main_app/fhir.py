"""Opt-in publication of approved blood pressure to a local FHIR R4 server."""

import os
import re

import httpx
from httpx import Client
from fastapi import HTTPException
from .fhir_mapping import map_draft


SYSTEM = 'urn:pulsepak:clinical-revision'
FHIR_ID = r'[A-Za-z0-9.\-]{1,64}'


def local_fhir_url():
    base = os.getenv('PULSEPAK_FHIR_URL', '').rstrip('/')
    if not re.fullmatch(r'http://127\.0\.0\.1:[0-9]{1,5}/fhir', base):
        raise HTTPException(503, 'Configure a local FHIR endpoint in PULSEPAK_FHIR_URL.')
    return base


def verify_context(client, patient, encounter):
    patient_ref = f'Patient/{patient}'
    encounter_ref = f'Encounter/{encounter}'
    capability = client.get('metadata').raise_for_status().json()
    if capability.get('fhirVersion') != '4.0.1':
        raise HTTPException(502, 'The local server must support FHIR R4 4.0.1.')
    person = client.get(patient_ref).raise_for_status().json()
    visit = client.get(encounter_ref).raise_for_status().json()
    absolute_patient_ref = f'{str(client.base_url).rstrip("/")}/{patient_ref}'
    if (person.get('resourceType') != 'Patient' or person.get('id') != patient
            or visit.get('resourceType') != 'Encounter' or visit.get('id') != encounter
            or visit.get('subject', {}).get('reference') not in {patient_ref, absolute_patient_ref}):
        raise HTTPException(422, 'The encounter does not reference the selected patient.')
    return capability


FHIR_HEADERS = {'Accept': 'application/fhir+json', 'Content-Type': 'application/fhir+json'}


def preview_draft(draft, patient, encounter, *, publication=False):
    base = local_fhir_url()
    items = map_draft(draft['content'], patient, encounter)
    try:
        with Client(base_url=f'{base}/', headers=FHIR_HEADERS, timeout=3, trust_env=False) as client:
            verify_context(client, patient, encounter)
            for item in items:
                resource = item['resource']
                if resource is None:
                    continue
                if publication and resource.get('status') == 'draft':
                    resource['status'] = 'active'
                response = client.post(f"{resource['resourceType']}/$validate", json=resource, timeout=20)
                if response.status_code not in (200, 400, 422):
                    response.raise_for_status()
                outcome = response.json()
                if outcome.get('resourceType') != 'OperationOutcome':
                    raise HTTPException(502, 'FHIR returned no validation result.')
                item['validation'] = [
                    {'severity': result['severity'], 'detail': result.get('diagnostics')
                     or result.get('details', {}).get('text') or result.get('code', 'Validation issue')}
                    for result in outcome.get('issue', [])
                    if result.get('severity') in {'error', 'fatal', 'warning'}
                ]
                if response.is_error and not any(issue['severity'] in {'error', 'fatal'} for issue in item['validation']):
                    item['validation'].append({'severity': 'error', 'detail': 'FHIR rejected the resource.'})
    except httpx.HTTPStatusError as exc:
        status = 422 if exc.response.status_code == 404 else 502
        raise HTTPException(status, 'FHIR could not validate the selected patient, encounter or draft.') from None
    except (httpx.RequestError, ValueError):
        raise HTTPException(502, 'FHIR validation is unavailable. Check the local server and retry.') from None
    return {'items': items}


def publish_blood_pressure(draft, run_id, revision, patient, encounter):
    base = local_fhir_url()
    patient_ref = f'Patient/{patient}'
    encounter_ref = f'Encounter/{encounter}'
    measurements = [
        item for item in draft['content']['measurements']
        if item['name'].strip().lower() in {'blood pressure', 'bp'}
        and item['assertion'] == 'present' and item['source'] == 'clinician_stated'
        and (item['unit'] or '').strip().lower() in {'mmhg', 'mm[hg]'}
    ]
    values = re.fullmatch(r'([1-9][0-9]{0,2})\s*/\s*([1-9][0-9]{0,2})', measurements[0]['value'].strip()) if len(measurements) == 1 else None
    if not values:
        raise HTTPException(422, 'Publication requires one clinician-stated blood pressure in mmHg, entered as systolic/diastolic.')

    identifier = f'{run_id}.{revision}'
    observation = {
        'resourceType': 'Observation', 'status': 'final',
        'identifier': [{'system': SYSTEM, 'value': identifier}],
        'category': [{'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/observation-category', 'code': 'vital-signs'}]}],
        'code': {'coding': [{'system': 'http://loinc.org', 'code': '85354-9'}]},
        'subject': {'reference': patient_ref}, 'encounter': {'reference': encounter_ref},
        'component': [
            {'code': {'coding': [{'system': 'http://loinc.org', 'code': code}]},
             'valueQuantity': {'value': int(value), 'unit': 'mmHg', 'system': 'http://unitsofmeasure.org', 'code': 'mm[Hg]'}}
            for code, value in zip(('8480-6', '8462-4'), values.groups())
        ],
    }
    try:
        with Client(base_url=f'{base}/', headers=FHIR_HEADERS, timeout=3, trust_env=False) as client:
            capability = verify_context(client, patient, encounter)
            if not any(resource.get('type') == 'Observation' and resource.get('conditionalCreate') is True
                       for rest in capability.get('rest', []) for resource in rest.get('resource', [])):
                raise HTTPException(502, 'The local server must support conditional creation of observations.')
            # HAPI can load its validation definitions on the first request.
            validation = client.post('Observation/$validate', json=observation, timeout=20).raise_for_status().json()
            if (validation.get('resourceType') != 'OperationOutcome'
                    or any(issue.get('severity') in {'error', 'fatal'} for issue in validation.get('issue', []))):
                raise HTTPException(422, 'The local FHIR server rejected observation validation.')
            created = client.post('Observation', json=observation, headers={
                'If-None-Exist': str(httpx.QueryParams({'identifier': f'{SYSTEM}|{identifier}'})),
                'Prefer': 'return=representation',
            }).raise_for_status()
            location = created.headers.get('Location', '')
            resource_path = location.removeprefix(f'{base}/')
            match = re.fullmatch(rf'(Observation/{FHIR_ID})(?:/_history/{FHIR_ID})?', resource_path)
            saved = client.get(match[1]).raise_for_status().json() if match else created.json()
            if (saved.get('resourceType') != 'Observation'
                    or {'system': SYSTEM, 'value': identifier} not in [
                        {key: item.get(key) for key in ('system', 'value')} for item in saved.get('identifier', [])
                    ]):
                raise HTTPException(502, 'FHIR did not confirm the observation. Retry the same revision to reconcile.')
            if saved.get('subject', {}).get('reference') != patient_ref or saved.get('encounter', {}).get('reference') != encounter_ref:
                raise HTTPException(409, 'This revision was previously published to a different patient or encounter.')
            resource_id = saved.get('id', '')
            if not re.fullmatch(FHIR_ID, resource_id):
                raise HTTPException(502, 'FHIR did not return an observation ID.')
            return {'observation_id': resource_id, 'created': created.status_code == 201}
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code == 404:
            raise HTTPException(422, 'The FHIR server could not find a required resource or endpoint.') from None
        if exc.response.status_code == 422:
            raise HTTPException(422, 'The FHIR server rejected the observation.') from None
        raise HTTPException(502, 'FHIR publication was not confirmed. Retry the same revision to reconcile.') from None
    except (httpx.RequestError, ValueError):
        raise HTTPException(502, 'FHIR publication was not confirmed. Check the local server and retry the same revision.') from None
