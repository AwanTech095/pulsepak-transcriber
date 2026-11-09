"""Independent experimental speaker runs. Never writes transcript jobs or revisions."""
from datetime import datetime, timezone
import hashlib
import json
import math
from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException

from check_openai_diarization import MODEL, transcribe_once

ACTIVE = {'queued', 'processing'}


def now():
    return datetime.now(timezone.utc).isoformat()


def validate_segments(document, duration):
    segments = document.get('segments')
    if not isinstance(segments, list) or not segments or len(segments) > 10000:
        raise ValueError('No usable speaker segments were returned, or the response is too large.')
    output, speakers, latest_end = [], {}, 0
    for index, item in enumerate(segments):
        if not isinstance(item, dict):
            raise ValueError('Invalid speaker segment.')
        start, end, speaker, text = (item.get(key) for key in ('start', 'end', 'speaker', 'text'))
        if (any(isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value)
                for value in (start, end)) or start < 0 or end <= start or end > duration + .25):
            raise ValueError('Speaker timestamps are invalid or outside the recording. Raw evidence is retained.')
        if not isinstance(speaker, str) or not speaker.strip() or len(speaker) > 80 or not isinstance(text, str) or len(text) > 500000:
            raise ValueError('Invalid speaker label or segment text. Raw evidence is retained.')
        if speaker not in speakers:
            number = len(speakers)
            speakers[speaker] = f'Speaker {chr(65 + number) if number < 26 else number + 1}'
        output.append({'id': f'segment-{index + 1:04}', 'speaker': speaker,
                       'start': start, 'end': end, 'text': text, 'overlap': start < latest_end})
        latest_end = max(latest_end, end)
    return output, [{'id': key, 'label': label} for key, label in speakers.items()]


class SpeakerRuns:
    def __init__(self, store, lifecycle, pool, api_key, transport=None):
        self.store, self.lifecycle, self.pool = store, lifecycle, pool
        self.api_key, self.transport = api_key, transport
        with store.connect() as conn:
            conn.execute('CREATE TABLE IF NOT EXISTS speaker_runs (job_id TEXT PRIMARY KEY, payload TEXT NOT NULL)')

    @staticmethod
    def write(conn, identifier, run):
        conn.execute('INSERT INTO speaker_runs VALUES (?, ?) ON CONFLICT(job_id) DO UPDATE SET payload=excluded.payload',
                     (identifier, json.dumps(run, ensure_ascii=False, allow_nan=False)))

    @staticmethod
    def job(conn, identifier):
        row = conn.execute('SELECT payload FROM jobs WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Recording not found.')
        return json.loads(row[0])

    @staticmethod
    def read(conn, identifier):
        row = conn.execute('SELECT payload FROM speaker_runs WHERE job_id=?', (identifier,)).fetchone()
        return json.loads(row[0]) if row else None

    def get(self, identifier):
        with self.store.connect() as conn:
            self.job(conn, identifier)
            return self.read(conn, identifier) or {'status': 'not_started', 'model': MODEL, 'experimental': True}

    def recover(self):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            for identifier, payload in conn.execute('SELECT job_id, payload FROM speaker_runs').fetchall():
                run = json.loads(payload)
                if run['status'] in ACTIVE:
                    run.update(status='failed', error='Backend stopped before the speaker result was saved. A request may have been billed. No automatic retry was made.',
                               finished_at=now())
                    self.write(conn, identifier, run)

    def start(self, identifier, retry=False):
        if not self.api_key:
            raise HTTPException(409, 'Configure backend/.env and restart the backend first.')
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            job = self.job(conn, identifier)
            if job['status'] not in {'needs_review', 'approved'}:
                raise HTTPException(409, 'Complete the original and English transcripts before running this experiment.')
            if not self.lifecycle.describe(job)['audio_available']:
                raise HTTPException(409, 'Stored audio is unavailable. Main transcripts remain accessible.')
            previous = self.read(conn, identifier)
            if previous and previous['status'] in ACTIVE | {'completed'}:
                return previous  # Repeated clicks cannot charge again.
            if previous and not retry:
                raise HTTPException(409, 'Inspect the failed run first; an explicit retry may incur another charge.')
            run = {'status': 'queued', 'model': MODEL, 'experimental': True, 'run_id': str(uuid4()),
                   'version': 1, 'attempt': (previous or {}).get('attempt', 0) + 1, 'created_at': now(),
                   'error': None, 'segments': [], 'speakers': [], 'roles': {}, 'previous_attempt': previous}
            self.write(conn, identifier, run)
        try:
            self.pool.submit(self.process, identifier, run['run_id'])
        except RuntimeError:
            self.update(identifier, run['run_id'], status='failed', error='Backend is stopping. Restart and explicitly retry.', finished_at=now())
            raise HTTPException(503, 'Backend is stopping. No speaker request was sent.') from None
        return run

    def update(self, identifier, run_id, **fields):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            run = self.read(conn, identifier)
            if run and run['run_id'] == run_id:
                run.update(fields)
                self.write(conn, identifier, run)

    def process(self, identifier, run_id):
        started = perf_counter()
        try:
            self.update(identifier, run_id, status='processing', started_at=now())
            job = self.store.get(identifier)
            path = self.lifecycle.audio_path(job)
            if not path.is_file() or (job.get('audio_sha256') and hashlib.sha256(path.read_bytes()).hexdigest() != job['audio_sha256']):
                raise ValueError('Stored audio is missing or changed. No speaker request was sent.')
            document, metadata = transcribe_once(path, self.api_key, transport=self.transport,
                                                  upload_filename=job['filename'])
            # Save raw evidence before interpreting times. Preferred transcripts are never touched.
            self.update(identifier, run_id, raw_response=document, metadata=metadata)
            segments, speakers = validate_segments(document, job['audio_seconds'])
            self.update(identifier, run_id, status='completed', segments=segments, speakers=speakers,
                        finished_at=now(), elapsed_seconds=round(perf_counter() - started, 3))
        except Exception as exc:
            message = str(exc) if isinstance(exc, (ValueError, RuntimeError)) else 'Speaker processing failed or timed out. The request may have been billed. No automatic retry was made.'
            # Never expose credentials, even in unexpected provider validation messages.
            if self.api_key:
                message = message.replace(self.api_key, '[REDACTED]')
            self.update(identifier, run_id, status='failed', error=message[:1500], finished_at=now(),
                        elapsed_seconds=round(perf_counter() - started, 3))

    def assign(self, identifier, run_id, version, roles):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            job = self.job(conn, identifier)
            if job['status'] in {'deleting', 'cleanup_failed'}:
                raise HTTPException(409, 'Recording deletion has been requested.')
            run = self.read(conn, identifier)
            if not run or run['status'] != 'completed' or run['run_id'] != run_id or run['version'] != version:
                raise HTTPException(409, 'Speaker result changed. Reload before assigning roles.')
            ids = {speaker['id'] for speaker in run['speakers']}
            if not set(roles).issubset(ids) or any(role not in {'doctor', 'patient', 'other', 'unknown'} for role in roles.values()):
                raise HTTPException(422, 'Choose a detected speaker and a supported role.')
            if any(list(roles.values()).count(role) > 1 for role in ('doctor', 'patient')):
                raise HTTPException(422, 'Assign at most one doctor and one patient; use Other for additional speakers.')
            run.update(roles=roles, version=version + 1, roles_assigned_at=now(), role_source='user')
            self.write(conn, identifier, run)
            return run
