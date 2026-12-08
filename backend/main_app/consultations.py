"""Reserve a recording identity and bind it to a synthetic HAPI visit."""

import json
import re

import httpx
from fastapi import HTTPException

from .fhir import FHIR_HEADERS, FHIR_ID, local_fhir_url
from .fhir_publication import (SYNTHETIC_TAG, automatic_patient, ensure_synthetic_encounter,
                               synthetic_practitioner, verify_synthetic_context)


def init_consultations(store):
    with store.connect() as conn:
        conn.execute('''CREATE TABLE IF NOT EXISTS consultation_visits (
            recording_id TEXT PRIMARY KEY, request TEXT NOT NULL, visit TEXT)''')


def recording_visit(store, recording_id):
    with store.connect() as conn:
        row = conn.execute('SELECT visit FROM consultation_visits WHERE recording_id=?', (recording_id,)).fetchone()
    if row and row[0] is None:
        raise HTTPException(409, 'Finish preparing the consultation before submitting the recording.')
    return json.loads(row[0]) if row else None


def start_consultation(store, recording_id, name, registration):
    if not automatic_patient():
        raise HTTPException(503, 'Synthetic patient registration is disabled.')
    practitioner = synthetic_practitioner()
    name = name.strip() if name else None
    registration = registration.strip() if registration else None
    if bool(name) == bool(registration):
        raise HTTPException(422, 'Enter a new patient name or a returning patient registration ID.')
    patient_id = recording_id if name else registration.removeprefix('PP-')
    if not re.fullmatch(FHIR_ID, patient_id):
        raise HTTPException(422, 'Enter a valid patient registration ID.')
    reservation = json.dumps({'name': name, 'patient_id': patient_id})
    with store.connect() as conn:
        conn.execute('BEGIN IMMEDIATE')
        if conn.execute('SELECT 1 FROM jobs WHERE id=?', (recording_id,)).fetchone():
            raise HTTPException(409, 'This recording already exists. Start a new consultation.')
        row = conn.execute('SELECT request, visit FROM consultation_visits WHERE recording_id=?',
                           (recording_id,)).fetchone()
        if row:
            if row[0] != reservation:
                raise HTTPException(409, 'This consultation was started for a different patient.')
            if row[1] is not None:
                return json.loads(row[1])
        else:
            conn.execute('INSERT INTO consultation_visits VALUES (?, ?, NULL)', (recording_id, reservation))

    reference = f'Patient/{patient_id}'
    try:
        with httpx.Client(base_url=f'{local_fhir_url()}/', headers=FHIR_HEADERS, timeout=10, trust_env=False) as client:
            patient_response = client.get(reference)
            if name and patient_response.status_code == 404:
                practitioner_response = client.get(f'Practitioner/{practitioner}').raise_for_status().json()
                if SYNTHETIC_TAG not in practitioner_response.get('meta', {}).get('tag', []):
                    raise HTTPException(403, 'Configure a tagged synthetic practitioner.')
                patient = {'resourceType': 'Patient', 'id': patient_id, 'active': True,
                           'name': [{'text': name}], 'meta': {'tag': [SYNTHETIC_TAG]}}
                client.put(reference, json=patient).raise_for_status()
                patient_response = client.get(reference)
            if patient_response.status_code == 404:
                raise HTTPException(404, 'No patient was found with that registration ID.')
            patient = patient_response.raise_for_status().json()
            verify_synthetic_context(client, patient_id, practitioner)
            names = patient.get('name', [])
            label = next((item.get('text') or item.get('family') for item in names
                          if item.get('text') or item.get('family')), patient_id)
            if name and label != name:
                raise HTTPException(409, 'The existing patient name does not match this registration request.')
        encounter = ensure_synthetic_encounter(recording_id, patient_id, status='in-progress')
    except httpx.HTTPError:
        raise HTTPException(502, 'Could not prepare the patient or visit in HAPI. Retry this consultation.') from None

    visit = {'recording_id': recording_id, 'patient_id': patient_id, 'encounter_id': encounter,
             'registration_id': f'PP-{patient_id}', 'patient_name': label}
    with store.connect() as conn:
        conn.execute('UPDATE consultation_visits SET visit=? WHERE recording_id=?', (json.dumps(visit), recording_id))
    return visit
