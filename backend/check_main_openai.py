"""Test one recording through the running local backend; never reads an API key."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import time
from uuid import uuid4

import httpx

from check_openai_diarization import FORMATS

ROOT = Path(__file__).resolve().parents[1]
BASE = "http://127.0.0.1:8001"


def save(path, value):
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    temporary.replace(path)


def upload_once(client, audio, directory):
    config = client.get('/api/config')
    config.raise_for_status()
    config = config.json()
    expected = {'provider': 'openai', 'model': 'gpt-4o-transcribe',
                'translation_model': 'gpt-4.1-mini', 'configured': True}
    if any(config.get(k) != value for k, value in expected.items()):
        raise ValueError('Backend models/key configuration differs from module 1. No upload sent.')
    content = audio.read_bytes()
    job_id = str(uuid4())
    metadata = {'job_id': job_id, 'audio_filename': audio.name,
                'audio_sha256': hashlib.sha256(content).hexdigest(), 'status': 'upload_started'}
    directory.mkdir(parents=True, exist_ok=False)
    save(directory / 'test.json', metadata)
    print('Uploading one recording. Backend processing uses API billing: one transcription and one translation request.', flush=True)
    response = client.post(f'/api/recordings/{job_id}', params={'filename': audio.name},
                          headers={'Content-Type': 'application/octet-stream'}, content=content)
    response.raise_for_status()
    metadata['status'] = 'uploaded'
    save(directory / 'test.json', metadata)
    return job_id


def watch(client, directory, job_id, wait_seconds):
    deadline = time.monotonic() + wait_seconds
    previous = None
    while True:
        response = client.get(f'/api/jobs/{job_id}')
        response.raise_for_status()
        job = response.json()
        save(directory / 'job.json', job)
        progress = (job['status'], job.get('processing_stage'))
        if progress != previous:
            print(f'Status: {progress[0]} | Stage: {progress[1] or "waiting"}', flush=True)
            previous = progress
        result = job.get('result') or {}
        for key, name in [('original_text', 'source-transcript.txt'), ('english_text', 'english-transcript.txt')]:
            if isinstance(result.get(key), str):
                (directory / name).write_text(result[key], encoding='utf-8')
        if job['status'] == 'needs_review':
            if not result.get('original_text', '').strip() or not result.get('english_text', '').strip():
                raise ValueError('Backend reported review-ready without both transcripts.')
            print('Backend module 1 completed. Both transcripts saved; compare them with the audio.', flush=True)
            return 0
        if job['status'] in {'failed', 'awaiting_provider'}:
            print(job.get('error') or 'Backend key is not configured; restart backend after editing backend/.env.', flush=True)
            print('No automatic processing retry. Any saved source is retained.', flush=True)
            return 1
        if time.monotonic() >= deadline:
            print('Still processing. Backend continues; resume this test folder to check later without uploading again.', flush=True)
            return 2
        time.sleep(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--audio', type=Path)
    mode.add_argument('--resume', type=Path, help='Previously printed test folder; only polls, never reuploads/reprocesses')
    parser.add_argument('--wait-seconds', type=int, default=120)
    args = parser.parse_args()
    if not 1 <= args.wait_seconds <= 900:
        parser.error('Use wait-seconds between 1 and 900.')
    if args.audio and (not args.audio.is_file() or args.audio.suffix.lower() not in FORMATS
                       or not 0 < args.audio.stat().st_size <= 25_000_000):
        parser.error('Choose an existing supported recording up to 25 MB.')
    directory = args.resume
    try:
        with httpx.Client(base_url=BASE, timeout=30, trust_env=False, follow_redirects=False) as client:
            if directory:
                job_id = json.loads((directory / 'test.json').read_text(encoding='utf-8'))['job_id']
            else:
                directory = ROOT / 'outputs/backend-openai' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ') + '-' + uuid4().hex[:8])
                print(f'Test folder: {directory.resolve()}', flush=True)
                job_id = upload_once(client, args.audio, directory)
            print(f'Job: {job_id}', flush=True)
            return watch(client, directory, job_id, args.wait_seconds)
    except httpx.RequestError:
        print('Could not connect to the local backend, or the connection timed out. Keep run_main_app.py running.', file=sys.stderr)
    except httpx.HTTPStatusError as exc:
        print(f'Backend returned HTTP {exc.response.status_code}. No automatic retry.', file=sys.stderr)
    except (ValueError, KeyError, TypeError, OSError):
        print('Test could not validate or save the backend response. Inspect the test folder before another upload.', file=sys.stderr)
    if directory and (directory / 'test.json').exists():
        print(f'Use --resume "{directory.resolve()}" to check the same job; do not reupload blindly.', file=sys.stderr)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
