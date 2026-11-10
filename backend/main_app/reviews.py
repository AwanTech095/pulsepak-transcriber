"""Transactional, local transcript revisions and exact-version review approval."""

from datetime import datetime, timezone
import hashlib
import json

from fastapi import HTTPException
from .clinical_runs import invalidate_clinical_input


class Reviews:
    def __init__(self, store):
        self.store = store
        with store.connect() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS transcript_revisions (
                job_id TEXT NOT NULL, revision INTEGER NOT NULL,
                created_at TEXT NOT NULL, origin TEXT NOT NULL,
                original_text TEXT NOT NULL, english_text TEXT NOT NULL,
                content_sha256 TEXT NOT NULL, PRIMARY KEY(job_id, revision))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS transcript_review_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, job_id TEXT NOT NULL,
                event TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL)''')

    @staticmethod
    def now():
        return datetime.now(timezone.utc).isoformat()

    @staticmethod
    def _persist(conn, job):
        conn.execute('UPDATE jobs SET payload=? WHERE id=?',
                     (json.dumps(job, ensure_ascii=False), job['id']))

    def _snapshot(self, conn, job, origin):
        content = json.dumps([job['corrected_original'], job['corrected_english']],
                             ensure_ascii=False, separators=(',', ':'))
        conn.execute('INSERT INTO transcript_revisions VALUES (?, ?, ?, ?, ?, ?, ?)',
                     (job['id'], job['current_revision'], self.now(), origin,
                      job['corrected_original'], job['corrected_english'],
                      hashlib.sha256(content.encode('utf-8')).hexdigest()))

    def _event(self, conn, job, event, revision=None):
        conn.execute('INSERT INTO transcript_review_events (job_id, event, revision, created_at) VALUES (?, ?, ?, ?)',
                     (job['id'], event, revision or job['current_revision'], self.now()))

    def _load(self, conn, job_id):
        row = conn.execute('SELECT payload FROM jobs WHERE id=?', (job_id,)).fetchone()
        if row is None:
            raise HTTPException(404, 'Recording not found.')
        job = json.loads(row[0])
        if job['status'] in {'needs_review', 'approved'} and 'current_revision' not in job:
            # Earlier edits cannot be reconstructed. Import only the current saved
            # snapshot, leaving raw provider output and all existing evidence intact.
            for field, raw in [('corrected_original', 'original_text'), ('corrected_english', 'english_text')]:
                if job.get(field) is None:
                    job[field] = (job.get('result') or {}).get(raw, '')
            if job['status'] == 'approved':
                job['legacy_approved_at'] = job.get('approved_at')
                job['review_notice'] = 'Earlier unversioned approval retained as history only. Review and approve this saved revision again.'
            job.update(current_revision=1, review_version=1, approved_revision=None,
                       approved_at=None, status='needs_review')
            self._snapshot(conn, job, 'baseline_snapshot')
            self._event(conn, job, 'baseline_created')
            self._persist(conn, job)
        return job

    def _run(self, job_id, action):
        # SQLite transaction protects checks and writes across separate connections,
        # not just threads sharing the app's in-memory lock.
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            job = self._load(conn, job_id)
            return action(conn, job)

    def get(self, job_id):
        return self._run(job_id, lambda conn, job: job)

    @staticmethod
    def _check(job, base_version):
        if job['status'] not in {'needs_review', 'approved'}:
            raise HTTPException(409, 'Wait for a complete transcript before reviewing.')
        if base_version != job['review_version']:
            raise HTTPException(409, 'This review changed in another session. Reload the latest saved review and compare your edits before saving or approving again.')

    def save(self, job_id, base_version, original, english):
        def action(conn, job):
            self._check(job, base_version)
            if (original, english) == (job['corrected_original'], job['corrected_english']):
                return job  # A repeated unchanged save preserves revision/approval.
            if job.get('approved_revision') is not None:
                self._event(conn, job, 'approval_invalidated', job['approved_revision'])
            job.update(current_revision=job['current_revision'] + 1,
                       review_version=job['review_version'] + 1,
                       corrected_original=original, corrected_english=english,
                       status='needs_review', approved_revision=None, approved_at=None)
            self._snapshot(conn, job, 'review_edit')
            invalidate_clinical_input(conn, job_id, self.now())
            self._event(conn, job, 'revision_saved')
            self._persist(conn, job)
            return job
        return self._run(job_id, action)

    def approve(self, job_id, base_version, revision):
        def action(conn, job):
            self._check(job, base_version)
            if revision != job['current_revision']:
                raise HTTPException(409, 'Only the current saved revision can be approved. Reload the review first.')
            if not job['corrected_original'].strip() or not job['corrected_english'].strip():
                raise HTTPException(422, 'Both source and English must contain reviewed text before approval.')
            if job.get('approved_revision') == revision:
                return job
            job.update(status='approved', approved_revision=revision, approved_at=self.now(),
                       review_version=job['review_version'] + 1)
            job.pop('review_notice', None)
            self._event(conn, job, 'approved')
            self._persist(conn, job)
            return job
        return self._run(job_id, action)

    def history(self, job_id):
        def action(conn, job):
            if job['status'] not in {'needs_review', 'approved'} or 'current_revision' not in job:
                raise HTTPException(409, 'No complete transcript is available for review yet.')
            columns = ['revision', 'created_at', 'origin', 'original_text', 'english_text', 'content_sha256']
            revisions = [dict(zip(columns, row)) for row in conn.execute(
                'SELECT revision, created_at, origin, original_text, english_text, content_sha256 FROM transcript_revisions WHERE job_id=? ORDER BY revision', (job_id,))]
            events = [dict(zip(['id', 'event', 'revision', 'created_at'], row)) for row in conn.execute(
                'SELECT id, event, revision, created_at FROM transcript_review_events WHERE job_id=? ORDER BY id', (job_id,))]
            return {'job_id': job_id, 'current_revision': job['current_revision'],
                    'review_version': job['review_version'], 'approved_revision': job['approved_revision'],
                    'revisions': revisions, 'events': events}
        return self._run(job_id, action)

    def export_snapshot(self, job_id, revision=None, base_version=None):
        """Read text and its approval context together, without changing history."""
        def action(conn, job):
            if job['status'] not in {'needs_review', 'approved'}:
                raise HTTPException(409, 'No complete transcript is available to export.')
            if base_version is not None:
                self._check(job, base_version)
            selected = job['current_revision'] if revision is None else revision
            row = conn.execute('''SELECT created_at, original_text, english_text, content_sha256
                FROM transcript_revisions WHERE job_id=? AND revision=?''', (job_id, selected)).fetchone()
            if row is None:
                raise HTTPException(404, 'Saved revision not found.')
            approval = conn.execute('''SELECT created_at FROM transcript_review_events
                WHERE job_id=? AND revision=? AND event='approved' ORDER BY id DESC LIMIT 1''',
                (job_id, selected)).fetchone()
            invalidation = conn.execute('''SELECT created_at FROM transcript_review_events
                WHERE job_id=? AND revision=? AND event='approval_invalidated' ORDER BY id DESC LIMIT 1''',
                (job_id, selected)).fetchone()
            current_approval = (job['status'] == 'approved' and job.get('approved_revision') == selected
                                and selected == job['current_revision'])
            if current_approval:
                status = 'approved'
            elif selected != job['current_revision']:
                status = 'superseded_approved' if approval else 'superseded_draft'
            else:
                status = 'draft'
            return {'job_id': job_id, 'filename': job['filename'], 'revision': selected,
                    'current_revision': job['current_revision'], 'review_version': job['review_version'],
                    'saved_at': row[0], 'original_text': row[1], 'english_text': row[2],
                    'content_sha256': row[3], 'status': status,
                    'approved_at': approval[0] if approval else None,
                    'approval_invalidated_at': invalidation[0] if invalidation else None,
                    'exported_at': self.now()}
        return self._run(job_id, action)
