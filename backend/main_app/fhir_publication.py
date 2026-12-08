"""Atomic publication and reconciliation for the synthetic FHIR workflow."""

from datetime import datetime
import os
import re
from uuid import NAMESPACE_URL, uuid5

import httpx
from fastapi import HTTPException

from .fhir import FHIR_HEADERS, FHIR_ID, SYSTEM, local_fhir_url, preview_draft, verify_context


SYNTHETIC_TAG = {'system': 'urn:pulsepak:development', 'code': 'synthetic'}


def synthetic_practitioner():
    practitioner = os.getenv('PULSEPAK_FHIR_SYNTHETIC_PRACTITIONER', '')
    if not re.fullmatch(FHIR_ID, practitioner):
        raise HTTPException(503, 'The synthetic FHIR publication workflow is disabled.')
    return practitioner


def automatic_patient():
    patient = os.getenv('PULSEPAK_FHIR_SYNTHETIC_PATIENT', '')
    return patient if re.fullmatch(FHIR_ID, patient) else None


def ensure_synthetic_encounter(job_id, patient, *, status='finished'):
    practitioner = synthetic_practitioner()
    encounter = str(uuid5(NAMESPACE_URL, f'{SYSTEM}:encounter:{job_id}'))
    resource = {'resourceType': 'Encounter', 'id': encounter, 'status': status,
                'class': {'system': 'http://terminology.hl7.org/CodeSystem/v3-ActCode', 'code': 'AMB'},
                'subject': {'reference': f'Patient/{patient}'}, 'meta': {'tag': [SYNTHETIC_TAG]}}
    try:
        with httpx.Client(base_url=f'{local_fhir_url()}/', headers=FHIR_HEADERS, timeout=10, trust_env=False) as client:
            verify_synthetic_context(client, patient, practitioner)
            path = f'Encounter/{encounter}'
            response = client.get(path)
            if response.status_code == 404:
                client.put(path, json=resource).raise_for_status()
            verify_context(client, patient, encounter)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, 'PulsePak could not start the synthetic FHIR visit. Retry the same draft.') from None
    return encounter


def validated_resources(draft, patient, encounter, practitioner):
    try:
        with httpx.Client(base_url=f'{local_fhir_url()}/', headers=FHIR_HEADERS, timeout=5, trust_env=False) as client:
            verify_synthetic_context(client, patient, practitioner)
    except (httpx.HTTPError, ValueError):
        raise HTTPException(422, 'The synthetic patient or practitioner could not be verified.') from None
    items = preview_draft(draft, patient, encounter, publication=True)['items']
    errors = [f"{item['section']} item {item['index'] + 1}" for item in items
              if item['severity'] == 'error'
              or any(issue['severity'] in {'error', 'fatal'} for issue in item.get('validation', []))]
    if errors:
        raise HTTPException(422, 'Correct the FHIR validation errors in ' + ', '.join(errors) + '.')
    resources = [item['resource'] for item in items if item['resource']]
    if not resources:
        raise HTTPException(422, 'The draft has no publishable FHIR resources.')
    return resources


def verify_synthetic_context(client, patient_id, practitioner_id):
    for reference in (f'Patient/{patient_id}', f'Practitioner/{practitioner_id}'):
        record = client.get(reference).raise_for_status().json()
        if not any(tag.get('system') == SYNTHETIC_TAG['system'] and tag.get('code') == SYNTHETIC_TAG['code']
                   for tag in record.get('meta', {}).get('tag', [])):
            raise HTTPException(403, 'Publication here is limited to a tagged synthetic patient and practitioner.')


def _publication_bundle(key, resources, practitioner, approved_at):
    entries = []
    targets = []
    for index, original in enumerate(resources):
        resource = dict(original)
        resource['id'] = str(uuid5(NAMESPACE_URL, f'{SYSTEM}:{key}:{index}'))
        resource['identifier'] = [{'system': SYSTEM, 'value': f'{key}.{index}'}]
        targets.append(f"{resource['resourceType']}/{resource['id']}")
        entries.append(resource)

    provenance = {
        'resourceType': 'Provenance', 'id': str(uuid5(NAMESPACE_URL, f'{SYSTEM}:{key}:provenance')),
        'target': [{'reference': target} for target in targets],
        'recorded': datetime.fromisoformat(approved_at).isoformat(timespec='milliseconds').replace('+00:00', 'Z'),
        'agent': [{'type': {'coding': [{'system': 'http://terminology.hl7.org/CodeSystem/provenance-participant-type',
                                        'code': 'verifier'}]}, 'who': {'reference': f'Practitioner/{practitioner}'}}],
        'entity': [{'role': 'source', 'what': {'identifier': {'system': SYSTEM, 'value': key}}}],
    }
    entries.append(provenance)
    return {'resourceType': 'Bundle', 'type': 'transaction', 'entry': [
        {'resource': resource, 'request': {'method': 'PUT', 'url': f"{resource['resourceType']}/{resource['id']}"}}
        for resource in entries
    ]}


def publish_transaction(key, approval, approved_at):
    patient, encounter, practitioner = (approval[field] for field in ('patient', 'encounter', 'practitioner'))
    if practitioner != synthetic_practitioner():
        raise HTTPException(409, 'The configured synthetic practitioner changed. Validate and approve again.')
    bundle = _publication_bundle(key, approval['resources'], practitioner, approved_at)
    entries = bundle['entry']
    try:
        with httpx.Client(base_url=f'{local_fhir_url()}/', headers=FHIR_HEADERS, timeout=15, trust_env=False) as client:
            verify_context(client, patient, encounter)
            verify_synthetic_context(client, patient, practitioner)
            present = []
            for entry in entries:
                response = client.get(entry['request']['url'])
                if response.status_code == 404:
                    continue
                saved = response.raise_for_status().json()
                if any(saved.get(field) != value for field, value in entry['resource'].items()):
                    raise HTTPException(409, 'A FHIR resource at this publication ID differs from the approved version.')
                present.append(entry['request']['url'])
            if present and len(present) != len(entries):
                raise HTTPException(409, 'FHIR returned only part of a prior publication. Resolve it before retrying.')
            if not present:
                result = client.post('', json=bundle).raise_for_status().json()
                statuses = [entry.get('response', {}).get('status', '') for entry in result.get('entry', [])]
                if (result.get('type') != 'transaction-response' or len(statuses) != len(entries)
                        or any(not status.startswith('2') for status in statuses)):
                    raise HTTPException(502, 'HAPI did not confirm every entry in the publication.')
            return {'resources': [entry['request']['url'] for entry in entries], 'created': not present}
    except (httpx.HTTPError, ValueError):
        raise HTTPException(502, 'FHIR publication was not confirmed. Retry the same revision to reconcile.') from None
