"""Exact-run research exports. No model requests or revision/approval changes."""

from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from zipfile import ZipFile, ZIP_DEFLATED

from fastapi import HTTPException

from .clinical_schema import ClinicalDraft


def pretty(value):
    return (json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode('utf-8')


def snapshot(conn, job, run, current_input):
    if run['status'] in {'queued', 'processing'}:
        raise HTTPException(409, 'Wait for this extraction run to finish before downloading.')
    approved = run['input_snapshot']
    source = approved['english_text']
    source_hash = hashlib.sha256(source.encode('utf-8')).hexdigest()
    if source_hash != approved['english_sha256']:
        raise HTTPException(409, 'Saved extraction input failed its integrity check.')
    row = conn.execute('''SELECT payload FROM clinical_draft_revisions
        WHERE job_id=? AND run_id=? AND revision=1''', (job['id'], run['run_id'])).fetchone()
    initial = json.loads(row[0]) if row else None
    if initial is not None:
        try:
            draft = ClinicalDraft.model_validate(initial)
            draft.validate_source(source)
            if (draft.provenance.job_id != job['id']
                    or draft.provenance.transcript_revision != approved['revision']):
                raise ValueError('Draft provenance mismatch')
        except ValueError:
            raise HTTPException(409, 'Saved initial draft failed its input integrity check.') from None
    elif run['status'] == 'completed':
        raise HTTPException(409, 'This completed run has no saved initial draft.')

    attempts = []
    for (payload,) in conn.execute('SELECT payload FROM clinical_extraction_runs WHERE job_id=? ORDER BY rowid', (job['id'],)):
        other = json.loads(payload)
        other_input = other['input_snapshot']
        if (other_input['revision'] != approved['revision']
                or other_input['english_sha256'] != source_hash
                or other_input['content_sha256'] != approved['content_sha256']):
            continue
        attempts.append({**{key: other.get(key) for key in (
            'run_id', 'status', 'failure_code', 'retry_of', 'created_at', 'started_at',
            'finished_at', 'elapsed_seconds', 'model', 'prompt_version', 'request_sha256')},
            'request_seconds': other.get('metadata', {}).get('request_seconds'),
            'usage': other.get('metadata', {}).get('usage'),
            'http_status': other.get('metadata', {}).get('http_status')})
    latest = conn.execute('SELECT MAX(revision) FROM clinical_draft_revisions WHERE job_id=? AND run_id=?',
                          (job['id'], run['run_id'])).fetchone()[0]
    request = run.get('request', {})
    request_config = {key: value for key, value in request.items() if key != 'messages'}
    system = [message.get('content') for message in request.get('messages', []) if message.get('role') == 'system']
    state = conn.execute('SELECT payload FROM clinical_reviews WHERE run_id=? AND job_id=?',
                         (run['run_id'], job['id'])).fetchone()
    review = json.loads(state[0]) if state else None
    metadata = {
        'export_schema_version': '1.0', 'exported_at_utc': datetime.now(timezone.utc).isoformat(),
        'job_id': job['id'], 'recording_filename': job['filename'], 'run_id': run['run_id'],
        'status': run['status'], 'failure_code': run.get('failure_code'),
        'input_kind': 'approved_english_translation', 'transcript_revision': approved['revision'],
        'transcript_approved_at': approved.get('approved_at'), 'english_sha256': source_hash,
        'input_content_sha256': approved['content_sha256'], 'input_is_current': current_input,
        'initial_clinical_revision': 1 if initial is not None else None,
        'latest_saved_clinical_revision': latest, 'clinical_review': review,
        'model': run.get('model'), 'prompt_version': run.get('prompt_version'),
        'prompt_sha256': run.get('prompt_sha256'), 'request_sha256': run.get('request_sha256'),
        'request_configuration': request_config, 'system_prompt': system,
        'created_at': run.get('created_at'), 'started_at': run.get('started_at'),
        'finished_at': run.get('finished_at'), 'elapsed_seconds': run.get('elapsed_seconds'),
        'provider_metadata': run.get('metadata', {}),
        'derived_missing_details': run.get('derived_missing_details', []),
        'attempts_same_approved_input': attempts,
        'failed_attempt_count': sum(a['status'] == 'failed' for a in attempts),
        'attempts_scope': 'This recording, exact approved transcript revision and content hash. Includes configuration changes; other input versions are excluded.',
        'raw_extraction_kind': 'Immutable initial validated clinical draft, revision 1; not the current edited draft or verbatim provider response.',
        'raw_extraction_sha256': hashlib.sha256(pretty(initial)).hexdigest() if initial is not None else None,
        'raw_provider_response_sha256': hashlib.sha256(run['raw_response_text'].encode('utf-8')).hexdigest()
            if isinstance(run.get('raw_response_text'), str) else None,
        'semantic_accuracy_verified': False,
        'timing_boundary': 'Provider request_seconds includes network/provider handling; elapsed_seconds is the saved worker-run duration. Missing fields remain null.',
    }
    return source, initial, metadata


def initial_json(initial):
    if initial is None:
        raise HTTPException(409, 'This run did not produce a validated initial draft. Download experiment files for its failure evidence.')
    return pretty(initial)


def experiment_zip(source, initial, metadata, run):
    stream = BytesIO()
    with ZipFile(stream, 'w', compression=ZIP_DEFLATED) as bundle:
        # No header in this file: its exact bytes are the input hashed in metadata.
        bundle.writestr('approved_english.txt', source.encode('utf-8'))
        bundle.writestr('extraction_meta.json', pretty(metadata))
        if initial is not None:
            bundle.writestr('raw_extraction.json', pretty(initial))
        if isinstance(run.get('raw_response_text'), str):
            bundle.writestr('raw_provider_response.json', run['raw_response_text'].encode('utf-8'))
        bundle.writestr('README.txt', (
            'Clinical extraction experiment evidence\n'
            'approved_english.txt: exact approved input used by this run. Revision/hash are in extraction_meta.json.\n'
            'raw_extraction.json: initial validated clinical revision 1 before reviewer edits. '
            'Absent if generation failed; do not treat a failure as an empty successful extraction.\n'
            'raw_provider_response.json: saved provider response, distinct from the validated draft.\n'
            'extraction_meta.json: saved model/configuration/status/timings/usage and related attempt metadata.\n'
            'Expected facts must be checked manually against approved_english.txt. '
            'This download does not validate meaning, generate a new result or approve a draft.\n'
            'Recordings sharing a scenario or split into parts are related samples, not independent scenarios.\n'
            'Contains consultation data; share only with the intended project team.\n'
        ).encode('utf-8'))
    return stream.getvalue()
