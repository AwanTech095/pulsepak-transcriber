"""Run or inspect clinical extraction through the local backend; never reads a key."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
from uuid import UUID, uuid4

import httpx

from check_clinical_extraction import review_html
from main_app.clinical_extraction import MODEL
from main_app.clinical_schema import ClinicalDraft

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8001'


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    temporary.replace(path)


def start(client, job_id, directory, retry_run_id=None):
    config = client.get('/api/config')
    config.raise_for_status()
    config = config.json()
    if (config.get('test_mode') or not config.get('configured')
            or config.get('clinical_extraction_model') != MODEL):
        raise ValueError('Restart the real backend with its existing API key and clinical extraction module. No start request was sent.')
    response = client.get(f'/api/jobs/{job_id}')
    response.raise_for_status()
    job = response.json()
    if job.get('status') != 'approved' or job.get('approved_revision') != job.get('current_revision'):
        raise ValueError('Save and approve both transcripts in the app first. This helper does not approve them for you.')
    directory.mkdir(parents=True, exist_ok=False)
    metadata = {'job_id': str(job_id), 'revision': job['current_revision'],
                'english_text': job['corrected_english'], 'status': 'start_requested'}
    save(directory / 'test.json', metadata)
    payload = {'base_version': job['review_version'], 'revision': job['current_revision']}
    if retry_run_id:
        payload['retry_run_id'] = str(retry_run_id)
    print('Requesting clinical extraction only. A new run uses API billing; matching existing runs are reused.', flush=True)
    response = client.post(f'/api/jobs/{job_id}/clinical-extraction', json=payload)
    save(directory / 'start-response.json', response.json())
    response.raise_for_status()
    metadata.update(run_id=response.json()['run_id'], status='started')
    save(directory / 'test.json', metadata)
    return metadata


def watch(client, directory, metadata, wait_seconds):
    job_id = str(UUID(metadata['job_id']))
    run_id = metadata.get('run_id')
    if not run_id:
        response = client.get(f'/api/jobs/{job_id}/clinical-extraction')
        response.raise_for_status()
        run = response.json()
        snapshot = run.get('input_snapshot', {})
        if snapshot.get('revision') != metadata['revision'] or snapshot.get('english_text') != metadata['english_text']:
            raise ValueError('No matching run found after an uncertain start. Inspect backend history; resume never sends another start request.')
        run_id = metadata['run_id'] = run['run_id']
        save(directory / 'test.json', metadata)
    run_id = str(UUID(run_id))
    deadline, previous = time.monotonic() + wait_seconds, None
    while True:
        response = client.get(f'/api/jobs/{job_id}/clinical-extraction/runs/{run_id}')
        response.raise_for_status()
        run = response.json()
        save(directory / 'run.json', run)
        progress = run['status'], run['stale']
        if progress != previous:
            print(f'Status: {progress[0]} | Stale input: {progress[1]}', flush=True)
            previous = progress
        if run['status'] == 'completed':
            draft = ClinicalDraft.model_validate(run['draft'])
            source = run['input_snapshot']['english_text']
            if (draft.provenance.job_id != job_id or draft.provenance.transcript_revision != metadata['revision']
                    or source != metadata['english_text']):
                raise ValueError('Saved draft does not match the requested input.')
            draft.validate_source(source)
            save(directory / 'clinical-draft.json', draft.model_dump())
            approval = (f"Local clinical approval: revision {run['approved_revision']}."
                        if run.get('approved_revision') else 'Clinical draft has not been approved.')
            notice = (f"Backend draft from approved transcript revision {draft.provenance.transcript_revision}. "
                      f"Stale input: {run['stale']}. {approval}")
            (directory / 'review.html').write_text(review_html(source, draft.content, input_notice=notice), encoding='utf-8')
            metadata['status'] = 'completed_stale' if run['stale'] else 'completed'
            save(directory / 'test.json', metadata)
            print('Saved review.html and clinical-draft.json. Generation is not clinical draft approval.', flush=True)
            return 0 if not run['stale'] else 1
        if run['status'] in {'failed', 'cancelled'}:
            print(f"Extraction stopped: {run.get('failure_code')}. Inspect run.json; no automatic retry.", flush=True)
            return 1
        if time.monotonic() >= deadline:
            print('Backend continues processing. Use --resume with this folder to poll without starting another run.', flush=True)
            return 2
        time.sleep(1)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--list', action='store_true', help='List recordings and review status; no processing')
    mode.add_argument('--job-id', type=UUID)
    mode.add_argument('--resume', type=Path, help='Printed test folder; polls only, never submits another start')
    parser.add_argument('--retry-run-id', type=UUID, help='Explicitly retry this exact failed run with --job-id')
    parser.add_argument('--wait-seconds', type=int, default=180)
    args = parser.parse_args(argv)
    if not 1 <= args.wait_seconds <= 900 or args.retry_run_id and not args.job_id:
        parser.error('Use wait-seconds 1–900; retry-run-id requires job-id.')
    directory = args.resume
    try:
        with httpx.Client(base_url=BASE, timeout=30, trust_env=False, follow_redirects=False) as client:
            if args.list:
                response = client.get('/api/jobs')
                response.raise_for_status()
                for job in response.json():
                    print(f"{job['id']} | {job['status']} | revision {job.get('current_revision', '-')} | {job['filename']}")
                return 0
            if directory:
                metadata = json.loads((directory / 'test.json').read_text(encoding='utf-8'))
            else:
                directory = ROOT / 'outputs/backend-clinical-extraction' / (
                    datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex[:8])
                print(f'Test folder: {directory.resolve()}', flush=True)
                metadata = start(client, args.job_id, directory, args.retry_run_id)
            return watch(client, directory, metadata, args.wait_seconds)
    except httpx.HTTPStatusError as exc:
        print(f'Backend returned HTTP {exc.response.status_code}. Inspect the saved response/backend state; no automatic retry.', file=sys.stderr)
    except httpx.RequestError:
        print('Local backend connection failed or timed out. Keep run_main_app.py running. No automatic retry.', file=sys.stderr)
    except (ValueError, OSError, KeyError, TypeError):
        print('Could not validate the input, backend state or saved files. Save and approve the transcript first; inspect the test folder before starting again.', file=sys.stderr)
    if directory and (directory / 'test.json').is_file():
        print(f'Poll without starting another run: --resume "{directory.resolve()}"', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
