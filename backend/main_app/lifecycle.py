"""Explicit local recording deletion; no scheduled expiry or provider calls."""

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from uuid import UUID

from fastapi import HTTPException

from colab_worker import EXTENSIONS


class Lifecycle:
    def __init__(self, store, *, recover=True):
        self.store = store
        with store.connect() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS recording_tombstones (
                job_id TEXT PRIMARY KEY, deleted_at TEXT NOT NULL)''')
        if recover:
            self.recover_interrupted()

    def recover_interrupted(self):
        # An interrupted explicit delete needs a visible retry, not silent expiry.
        for job in self.store.list():
            if job['status'] == 'deleting':
                self._failed(job['id'], 'Deletion was interrupted. Retry deletion to finish cleanup.')

    def audio_path(self, job):
        identifier = str(UUID(job['id']))
        if identifier != job['id'] or job['extension'] not in EXTENSIONS:
            raise ValueError('Invalid recording storage reference.')
        target = self.store.root / (identifier + job['extension'])
        # Never follow a link or resolve outside this recording store.
        if target.is_symlink() or target.resolve().parent != self.store.root:
            raise ValueError('Unsafe recording storage reference.')
        return target

    def describe(self, job):
        try:
            available = self.audio_path(job).is_file() and job['status'] not in {'deleting', 'cleanup_failed'}
        except (OSError, ValueError):
            available = False
        return {**job, 'audio_available': available}

    def deleted(self, job_id):
        with self.store.connect() as conn:
            return conn.execute('SELECT 1 FROM recording_tombstones WHERE job_id=?', (job_id,)).fetchone() is not None

    @staticmethod
    def _write(conn, job):
        conn.execute('UPDATE jobs SET payload=? WHERE id=?', (json.dumps(job, ensure_ascii=False), job['id']))

    def _failed(self, job_id, message):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT payload FROM jobs WHERE id=?', (job_id,)).fetchone()
            if row:
                job = json.loads(row[0])
                job['status'] = 'cleanup_failed'
                job.setdefault('deletion', {})['error'] = message
                self._write(conn, job)

    def delete(self, job_id, base_version=None):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            row = conn.execute('SELECT payload FROM jobs WHERE id=?', (job_id,)).fetchone()
            if row is None:
                if conn.execute('SELECT 1 FROM recording_tombstones WHERE job_id=?', (job_id,)).fetchone():
                    return {'id': job_id, 'deleted': True}  # Safe duplicate retry.
                raise HTTPException(404, 'Recording not found.')
            job = json.loads(row[0])
            if job['status'] in {'queued', 'processing', 'deleting'}:
                raise HTTPException(409, 'Wait for active processing or deletion to finish before deleting this recording.')
            has_speakers = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speaker_runs'").fetchone()
            if has_speakers:
                speaker_row = conn.execute('SELECT payload FROM speaker_runs WHERE job_id=?', (job_id,)).fetchone()
                if speaker_row and json.loads(speaker_row[0])['status'] in {'queued', 'processing'}:
                    raise HTTPException(409, 'Wait for experimental speaker detection to finish before deleting this recording.')
            has_clinical = conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='clinical_extraction_runs'").fetchone()
            if has_clinical:
                for (payload,) in conn.execute('SELECT payload FROM clinical_extraction_runs WHERE job_id=?', (job_id,)):
                    if json.loads(payload)['status'] in {'queued', 'processing'}:
                        raise HTTPException(409, 'Wait for clinical extraction to finish before deleting this recording.')
            if job.get('review_version') != base_version:
                raise HTTPException(409, 'The saved review changed. Reload it before confirming deletion again.')
            previous = job.get('deletion') or {}
            job['deletion'] = {'requested_at': previous.get('requested_at') or datetime.now(timezone.utc).isoformat(),
                               'attempts': previous.get('attempts', 0) + 1, 'error': None}
            job['status'] = 'deleting'
            self._write(conn, job)
        try:
            target = self.audio_path(job)
            target.unlink(missing_ok=True)
            with self.store.connect() as conn:
                conn.execute('BEGIN IMMEDIATE')
                conn.execute('DELETE FROM transcript_review_events WHERE job_id=?', (job_id,))
                conn.execute('DELETE FROM transcript_revisions WHERE job_id=?', (job_id,))
                if has_speakers:
                    conn.execute('DELETE FROM speaker_runs WHERE job_id=?', (job_id,))
                if has_clinical:
                    conn.execute('DELETE FROM clinical_review_events WHERE job_id=?', (job_id,))
                    if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='clinical_fhir_publications'").fetchone():
                        conn.execute('DELETE FROM clinical_fhir_publications WHERE job_id=?', (job_id,))
                    conn.execute('DELETE FROM clinical_reviews WHERE job_id=?', (job_id,))
                    conn.execute('DELETE FROM clinical_draft_revisions WHERE job_id=?', (job_id,))
                    conn.execute('DELETE FROM clinical_extraction_runs WHERE job_id=?', (job_id,))
                if conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='consultation_visits'").fetchone():
                    conn.execute('DELETE FROM consultation_visits WHERE recording_id=?', (job_id,))
                conn.execute('DELETE FROM jobs WHERE id=?', (job_id,))
                # UUID/time only: reject stale offline reuploads without retaining text.
                conn.execute('INSERT OR IGNORE INTO recording_tombstones VALUES (?, ?)',
                             (job_id, datetime.now(timezone.utc).isoformat()))
        except (OSError, ValueError, sqlite3.Error):
            message = 'Deletion is not complete. Close playback/file programs, check local storage permissions, and retry deletion.'
            try:
                self._failed(job_id, message)
            except sqlite3.Error:
                pass  # Durable deleting intent is recovered after storage works again.
            raise HTTPException(503, message) from None
        return {'id': job_id, 'deleted': True}
