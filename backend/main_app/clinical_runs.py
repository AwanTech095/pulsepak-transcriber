"""Approved-input extraction, immutable clinical revisions and local exact-version approval."""

from datetime import datetime, timezone
import json
from time import perf_counter
from uuid import uuid4

from fastapi import HTTPException
import httpx
from pydantic import ValidationError

from .clinical_extraction import (
    MODEL, PROMPT_PATH, PROMPT_VERSION, ExtractionError, build_request,
    load_json, parse_response, request_once, text_hash, validate_details,
)
from .clinical_schema import ClinicalDraft
from .clinical_exports import snapshot as export_snapshot, initial_json, experiment_zip

ACTIVE = {"queued", "processing"}


def now():
    return datetime.now(timezone.utc).isoformat()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def invalidate_clinical_input(conn, job_id, at):
    """Called inside the transcript edit transaction; keep prior approval events."""
    if not conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='clinical_reviews'").fetchone():
        return
    for run_id, payload in conn.execute('SELECT run_id, payload FROM clinical_reviews WHERE job_id=?', (job_id,)).fetchall():
        state = json.loads(payload)
        if state['approved_revision'] is not None:
            conn.execute('INSERT INTO clinical_review_events (run_id, job_id, event, revision, created_at) VALUES (?, ?, ?, ?, ?)',
                         (run_id, job_id, 'input_approval_invalidated', state['approved_revision'], at))
        state.update(approved_revision=None, approved_at=None, review_version=state['review_version'] + 1)
        state.pop('fhir_approval', None)
        conn.execute('UPDATE clinical_reviews SET payload=? WHERE run_id=?', (encoded(state), run_id))


class ClinicalRuns:
    def __init__(self, store, reviews, pool, api_key, transport=None):
        self.store, self.reviews, self.pool = store, reviews, pool
        self.api_key, self.transport = api_key, transport
        with store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            conn.execute('''CREATE TABLE IF NOT EXISTS clinical_extraction_runs (
                run_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL)''')
            conn.execute('CREATE INDEX IF NOT EXISTS clinical_runs_job ON clinical_extraction_runs(job_id)')
            conn.execute('''CREATE TABLE IF NOT EXISTS clinical_draft_revisions (
                run_id TEXT NOT NULL, job_id TEXT NOT NULL, revision INTEGER NOT NULL,
                created_at TEXT NOT NULL, payload TEXT NOT NULL, PRIMARY KEY(run_id, revision))''')
            conn.execute('''CREATE TABLE IF NOT EXISTS clinical_reviews (
                run_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, payload TEXT NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS clinical_review_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL, job_id TEXT NOT NULL,
                event TEXT NOT NULL, revision INTEGER NOT NULL, created_at TEXT NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS clinical_fhir_publications (
                run_id TEXT NOT NULL, job_id TEXT NOT NULL, revision INTEGER NOT NULL,
                payload TEXT NOT NULL, PRIMARY KEY(run_id, revision))''')

    @staticmethod
    def _event(conn, run, event, revision):
        conn.execute('INSERT INTO clinical_review_events (run_id, job_id, event, revision, created_at) VALUES (?, ?, ?, ?, ?)',
                     (run['run_id'], run['job_id'], event, revision, now()))

    @staticmethod
    def _write_review(conn, run, state):
        conn.execute('UPDATE clinical_reviews SET payload=? WHERE run_id=?', (encoded(state), run['run_id']))

    def _review(self, conn, job, run):
        row = conn.execute('SELECT payload FROM clinical_reviews WHERE run_id=?', (run['run_id'],)).fetchone()
        if row:
            state = json.loads(row[0])
        else:
            revision = conn.execute('SELECT MAX(revision) FROM clinical_draft_revisions WHERE run_id=?', (run['run_id'],)).fetchone()[0]
            if revision is None:
                return None
            state = {'current_revision': revision, 'review_version': 1, 'approved_revision': None, 'approved_at': None}
            conn.execute('INSERT INTO clinical_reviews VALUES (?, ?, ?)', (run['run_id'], run['job_id'], encoded(state)))
            self._event(conn, run, 'draft_created', revision)
        # Also protect imported/legacy state not edited through Reviews.save.
        if state['approved_revision'] is not None and not self._current(job, run):
            self._event(conn, run, 'input_approval_invalidated', state['approved_revision'])
            state.update(approved_revision=None, approved_at=None, review_version=state['review_version'] + 1)
            state.pop('fhir_approval', None)
            self._write_review(conn, run, state)
        return state

    @staticmethod
    def _write(conn, run):
        conn.execute('UPDATE clinical_extraction_runs SET payload=? WHERE run_id=?',
                     (encoded(run), run['run_id']))

    @staticmethod
    def _read(conn, job_id, run_id=None):
        if run_id:
            row = conn.execute('SELECT payload FROM clinical_extraction_runs WHERE job_id=? AND run_id=?',
                               (job_id, run_id)).fetchone()
        else:
            row = conn.execute('SELECT payload FROM clinical_extraction_runs WHERE job_id=? ORDER BY rowid DESC LIMIT 1',
                               (job_id,)).fetchone()
        return json.loads(row[0]) if row else None

    @staticmethod
    def _current(job, run):
        snapshot = run['input_snapshot']
        return (job['status'] == 'approved' and bool(job.get('approved_at'))
                and job.get('current_revision') == job.get('approved_revision') == snapshot['revision']
                and job.get('corrected_original') == snapshot['original_text']
                and job.get('corrected_english') == snapshot['english_text'])

    def _describe(self, conn, job, run, *, detail=True):
        result = {key: value for key, value in run.items() if key != 'request'}
        try:
            prompt = PROMPT_PATH.read_text(encoding='utf-8').strip()
            request = build_request(run['input_snapshot']['english_text'], prompt)
            result['configuration_current'] = text_hash(encoded(request)) == run['request_sha256']
        except (OSError, ExtractionError):
            result['configuration_current'] = False
        state = self._review(conn, job, run)
        latest = self._read(conn, job['id'])
        result.update(stale=not self._current(job, run), human_review_required=True,
                      semantic_accuracy_verified=False, is_latest=bool(latest and latest['run_id'] == run['run_id']),
                      review_version=state['review_version'] if state else None,
                      approved_revision=state['approved_revision'] if state else None,
                      approved_at=state['approved_at'] if state else None,
                      clinical_approval_status='approved' if state and state['approved_revision'] else 'not_reviewed')
        if detail:
            from .fhir_publication import automatic_patient

            result['fhir_automatic'] = automatic_patient() is not None
            row = conn.execute('''SELECT revision, payload FROM clinical_draft_revisions
                WHERE run_id=? ORDER BY revision DESC LIMIT 1''', (run['run_id'],)).fetchone()
            result.update(draft_revision=row[0] if row else None,
                          draft=json.loads(row[1]) if row else None)
            if state and state.get('fhir_approval'):
                target = state['fhir_approval']
                receipt = self._fhir_receipt(conn, run['run_id'], state['current_revision'])
                result['fhir_publication'] = {
                    'patient_id': target['patient'], 'encounter_id': target['encounter'],
                    'status': receipt['status'] if receipt else 'ready',
                    'resources': receipt.get('resources', []) if receipt else [],
                }
        else:
            for key in ('raw_response', 'raw_response_text', 'input_snapshot'):
                result.pop(key, None)
            result['input_revision'] = run['input_snapshot']['revision']
        return result

    def _check_review(self, conn, job, run_id, base_version, transcript_base_version):
        run = self._read(conn, job['id'], run_id)
        latest = self._read(conn, job['id'])
        if not run:
            raise HTTPException(404, 'Clinical extraction run not found for this recording.')
        if (run['status'] != 'completed' or not latest or latest['run_id'] != run_id
                or not self._current(job, run) or job.get('review_version') != transcript_base_version):
            raise HTTPException(409, 'The clinical input or selected run is outdated. Review the current approved transcript and reload the clinical draft.')
        state = self._review(conn, job, run)
        if not state or state['review_version'] != base_version:
            raise HTTPException(409, 'The clinical draft changed in another session. Your edits were not saved; reload and compare before trying again.')
        return run, state

    def save_review(self, job_id, run_id, base_version, transcript_base_version, content):
        def action(conn, job):
            run, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            try:
                content.validate_evidence(run['input_snapshot']['english_text'])
                validate_details(content)
            except ValueError:
                raise HTTPException(422, 'Check evidence quotes/positions and missing medicine or measurement details before saving.') from None
            previous = json.loads(conn.execute('SELECT payload FROM clinical_draft_revisions WHERE run_id=? AND revision=?',
                                              (run_id, state['current_revision'])).fetchone()[0])
            if previous['content'] == content.model_dump():
                return self._describe(conn, job, run)
            if state['approved_revision']:
                self._event(conn, run, 'approval_invalidated', state['approved_revision'])
            draft = ClinicalDraft.model_validate({**previous, 'content': content.model_dump()})
            draft.validate_source(run['input_snapshot']['english_text'])
            revision = state['current_revision'] + 1
            conn.execute('INSERT INTO clinical_draft_revisions VALUES (?, ?, ?, ?, ?)',
                         (run_id, job_id, revision, now(), encoded(draft.model_dump())))
            state.update(current_revision=revision, review_version=state['review_version'] + 1,
                         approved_revision=None, approved_at=None)
            state.pop('fhir_approval', None)
            self._write_review(conn, run, state)
            self._event(conn, run, 'revision_saved', revision)
            return self._describe(conn, job, run)
        return self.reviews._run(job_id, action)

    def approve_review(self, job_id, run_id, base_version, transcript_base_version, revision):
        def action(conn, job):
            run, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            if revision != state['current_revision']:
                raise HTTPException(409, 'Only the current saved clinical revision can be approved.')
            if state['approved_revision'] != revision:
                state.update(approved_revision=revision, approved_at=now(), review_version=state['review_version'] + 1)
                self._write_review(conn, run, state)
                self._event(conn, run, 'approved', revision)
            return self._describe(conn, job, run)
        return self.reviews._run(job_id, action)

    def preview_fhir(self, job_id, run_id, base_version, transcript_base_version, revision, patient, encounter):
        from .fhir import preview_draft

        def snapshot(conn, job):
            _, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            if revision != state['current_revision']:
                raise HTTPException(409, 'Reload the current saved clinical revision before validation.')
            row = conn.execute('SELECT payload FROM clinical_draft_revisions WHERE run_id=? AND revision=?',
                               (run_id, revision)).fetchone()
            return json.loads(row[0])

        draft = self.reviews._run(job_id, snapshot)
        result = preview_draft(draft, patient, encounter)
        self.reviews._run(job_id, snapshot)
        return result

    def publish_fhir(self, job_id, run_id, base_version, transcript_base_version, revision, patient, encounter):
        from .fhir import publish_blood_pressure

        def action(conn, job):
            _, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            if revision != state['current_revision'] or revision != state['approved_revision']:
                raise HTTPException(409, 'Approve the current saved clinical revision before publishing.')
            visit = job.get('consultation')
            if visit and (patient, encounter) != (visit['patient_id'], visit['encounter_id']):
                raise HTTPException(409, 'This recording is linked to a different patient or visit.')
            row = conn.execute('SELECT payload FROM clinical_draft_revisions WHERE run_id=? AND revision=?',
                               (run_id, revision)).fetchone()
            return publish_blood_pressure(json.loads(row[0]), run_id, revision, patient, encounter)

        return self.reviews._run(job_id, action)

    @staticmethod
    def _fhir_receipt(conn, run_id, revision):
        row = conn.execute('SELECT payload FROM clinical_fhir_publications WHERE run_id=? AND revision=?',
                           (run_id, revision)).fetchone()
        return json.loads(row[0]) if row else None

    def approve_fhir_draft(self, job_id, run_id, base_version, transcript_base_version, revision, patient, encounter):
        from .fhir_publication import synthetic_practitioner, validated_resources

        practitioner = synthetic_practitioner()

        def current(conn, job):
            run, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            if revision != state['current_revision']:
                raise HTTPException(409, 'Only the current saved revision can be approved for publication.')
            visit = job.get('consultation')
            if visit and (patient, encounter) != (visit['patient_id'], visit['encounter_id']):
                raise HTTPException(409, 'This recording is linked to a different patient or visit.')
            if state.get('fhir_approval') or self._fhir_receipt(conn, run_id, revision):
                raise HTTPException(409, 'This revision already has a FHIR approval or publication record.')
            return run, state

        def snapshot(conn, job):
            current(conn, job)
            row = conn.execute('SELECT payload FROM clinical_draft_revisions WHERE run_id=? AND revision=?',
                               (run_id, revision)).fetchone()
            return json.loads(row[0])

        draft = self.reviews._run(job_id, snapshot)
        resources = validated_resources(draft, patient, encounter, practitioner)

        def approve(conn, job):
            run, state = current(conn, job)
            approval = {'patient': patient, 'encounter': encounter, 'practitioner': practitioner, 'resources': resources}
            state.update(approved_revision=revision, approved_at=now(), review_version=base_version + 1,
                         fhir_approval=approval)
            self._write_review(conn, run, state)
            self._event(conn, run, 'fhir_approved', revision)
            return self._describe(conn, job, run)

        return self.reviews._run(job_id, approve)

    def publish_fhir_draft(self, job_id, run_id, base_version, transcript_base_version, revision):
        from .fhir_publication import publish_transaction

        def publish(conn, job):
            run, state = self._check_review(conn, job, run_id, base_version, transcript_base_version)
            approval = state.get('fhir_approval')
            if not approval or revision != state['current_revision'] or revision != state['approved_revision']:
                raise HTTPException(409, 'Validate and approve the current FHIR draft before publication.')
            receipt = self._fhir_receipt(conn, run_id, revision)
            if receipt and receipt['status'] == 'succeeded':
                return {**receipt, 'created': False}
            try:
                result = publish_transaction(f'{run_id}.{revision}', approval, state['approved_at'])
                receipt = {'status': 'succeeded', **result}
                self._event(conn, run, 'fhir_published', revision)
                error = None
            except HTTPException as exc:
                receipt = {'status': 'failed', 'error': exc.detail}
                error = exc
            conn.execute('INSERT OR REPLACE INTO clinical_fhir_publications VALUES (?, ?, ?, ?)',
                         (run_id, job_id, revision, encoded(receipt)))
            return error or receipt

        result = self.reviews._run(job_id, publish)
        if isinstance(result, HTTPException):
            raise result
        return result

    def approve_and_publish_synthetic(self, job_id, run_id, base_version, transcript_base_version, revision):
        from .fhir_publication import automatic_patient, ensure_synthetic_encounter, synthetic_practitioner

        default_patient = automatic_patient()
        if not default_patient:
            raise HTTPException(503, 'Automatic synthetic FHIR publication is disabled.')
        practitioner = synthetic_practitioner()

        def check(conn, job):
            visit = job.get('consultation')
            patient = visit['patient_id'] if visit else default_patient
            run = self._read(conn, job_id, run_id)
            if not run:
                raise HTTPException(404, 'Clinical extraction run not found for this recording.')
            state = self._review(conn, job, run)
            approval = state.get('fhir_approval') if state else None
            current_version = state['review_version'] if state else base_version
            if approval:
                if (approval['patient'] != patient or approval['practitioner'] != practitioner
                        or revision != state['approved_revision']
                        or (visit and approval['encounter'] != visit['encounter_id'])):
                    raise HTTPException(409, 'The existing FHIR approval is bound to a different target or revision.')
                if base_version not in {current_version, current_version - 1}:
                    raise HTTPException(409, 'Reload the current clinical revision before publishing.')
            self._check_review(conn, job, run_id, current_version if approval else base_version, transcript_base_version)
            if revision != state['current_revision']:
                raise HTTPException(409, 'Only the current saved revision can be approved for publication.')
            return current_version, bool(approval), patient, visit

        version, approved, patient, visit = self.reviews._run(job_id, check)
        if not approved:
            encounter = visit['encounter_id'] if visit else ensure_synthetic_encounter(job_id, patient)
            result = self.approve_fhir_draft(job_id, run_id, version, transcript_base_version, revision, patient, encounter)
            version = result['review_version']
        return self.publish_fhir_draft(job_id, run_id, version, transcript_base_version, revision)

    def revisions(self, job_id, run_id):
        def action(conn, job):
            run = self._read(conn, job_id, run_id)
            if not run:
                raise HTTPException(404, 'Clinical extraction run not found for this recording.')
            self._review(conn, job, run)
            rows = conn.execute('SELECT revision, created_at, payload FROM clinical_draft_revisions WHERE run_id=? ORDER BY revision', (run_id,)).fetchall()
            events = conn.execute('SELECT id, event, revision, created_at FROM clinical_review_events WHERE run_id=? ORDER BY id', (run_id,)).fetchall()
            return {'run_id': run_id, 'revisions': [{'revision': row[0], 'created_at': row[1],
                    'origin': 'model' if row[0] == 1 else 'reviewer', 'draft': json.loads(row[2])} for row in rows],
                    'events': [dict(zip(['id', 'event', 'revision', 'created_at'], row)) for row in events]}
        return self.reviews._run(job_id, action)

    def get(self, job_id, run_id=None):
        def action(conn, job):
            run = self._read(conn, job_id, run_id)
            if run is None and run_id:
                raise HTTPException(404, 'Clinical extraction run not found for this recording.')
            return self._describe(conn, job, run) if run else {'status': 'not_started', 'model': MODEL, 'draft': None}
        return self.reviews._run(job_id, action)

    def history(self, job_id):
        def action(conn, job):
            rows = conn.execute('SELECT payload FROM clinical_extraction_runs WHERE job_id=? ORDER BY rowid', (job_id,))
            return {'job_id': job_id, 'runs': [self._describe(conn, job, json.loads(row[0]), detail=False)
                                             for row in rows.fetchall()]}
        return self.reviews._run(job_id, action)

    def export(self, job_id, run_id, format):
        def action(conn, job):
            run = self._read(conn, job_id, run_id)
            if run is None:
                raise HTTPException(404, 'Clinical extraction run not found for this recording.')
            source, initial, metadata = export_snapshot(conn, job, run, self._current(job, run))
            if format == 'json':
                return initial_json(initial)
            return experiment_zip(source, initial, metadata, run)
        return self.reviews._run(job_id, action)

    def recover(self):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            for row in conn.execute('SELECT payload FROM clinical_extraction_runs').fetchall():
                run = json.loads(row[0])
                if run['status'] in ACTIVE:
                    run.update(status='failed', failure_code='interrupted', finished_at=now(),
                               error='Backend stopped before extraction finished. A request may have been billed. Inspect this run before explicitly retrying.')
                    self._write(conn, run)

    def start(self, job_id, base_version, revision, retry_run_id=None):
        if not self.api_key:
            raise HTTPException(409, 'Configure backend/.env and restart the backend first.')
        try:
            prompt = PROMPT_PATH.read_text(encoding='utf-8').strip()
        except OSError:
            raise HTTPException(503, 'Clinical extraction prompt is unavailable. No request was sent.') from None

        def reserve(conn, job):
            self.reviews._check(job, base_version)
            if (job['status'] != 'approved' or job.get('approved_revision') != revision
                    or job.get('current_revision') != revision or not job.get('approved_at')):
                raise HTTPException(409, 'Save and approve the current source and English transcript revision before extracting.')
            row = conn.execute('''SELECT original_text, english_text, content_sha256 FROM transcript_revisions
                WHERE job_id=? AND revision=?''', (job_id, revision)).fetchone()
            if not row or (row[0], row[1]) != (job['corrected_original'], job['corrected_english']):
                raise HTTPException(409, 'Saved transcript snapshot does not match the approved review. No extraction was queued.')
            if text_hash(encoded([row[0], row[1]])) != row[2]:
                raise HTTPException(409, 'Saved transcript snapshot failed its integrity check. No extraction was queued.')
            try:
                request = build_request(row[1], prompt)
            except ExtractionError:
                raise HTTPException(422, 'Use a nonempty approved English transcript up to 30,000 characters and a valid extraction prompt.') from None
            fingerprint = text_hash(encoded(request))
            previous = self._read(conn, job_id)
            same = previous and previous['input_snapshot']['revision'] == revision and previous['request_sha256'] == fingerprint
            if previous and previous['status'] in ACTIVE:
                if same:
                    return previous, False
                raise HTTPException(409, 'Wait for the active clinical extraction to finish before starting another.')
            if same:
                if previous['status'] == 'completed' or (retry_run_id and previous.get('retry_of') == retry_run_id):
                    return previous, False
                if retry_run_id != previous['run_id']:
                    raise HTTPException(409, 'Inspect the failed run first, then retry using its exact run ID. A retry may incur another charge.')
            elif retry_run_id:
                raise HTTPException(409, 'Retry target no longer matches this approved input and extraction configuration. Reload first.')
            run = {'run_id': str(uuid4()), 'job_id': job_id, 'status': 'queued', 'created_at': now(),
                   'started_at': None, 'finished_at': None, 'error': None, 'failure_code': None,
                   'model': MODEL, 'prompt_version': PROMPT_VERSION, 'prompt_sha256': text_hash(prompt),
                   'request_sha256': fingerprint, 'request': request,
                   'retry_of': previous['run_id'] if same else None,
                   'input_snapshot': {'revision': revision, 'review_version': job['review_version'],
                                      'approved_at': job['approved_at'], 'original_text': row[0],
                                      'english_text': row[1], 'content_sha256': row[2],
                                      'english_sha256': text_hash(row[1])}}
            conn.execute('INSERT INTO clinical_extraction_runs VALUES (?, ?, ?)',
                         (run['run_id'], job_id, encoded(run)))
            return run, True

        run, created = self.reviews._run(job_id, reserve)
        if created:
            try:
                self.pool.submit(self.process, job_id, run['run_id'])
            except RuntimeError:
                self._update(job_id, run['run_id'], expected=ACTIVE, status='failed',
                             failure_code='not_scheduled', finished_at=now(),
                             error='Backend is stopping. No extraction request was sent. Restart and explicitly retry.')
                raise HTTPException(503, 'Backend is stopping. No extraction request was sent.') from None
        return self.get(job_id, run['run_id'])

    def _update(self, job_id, run_id, *, expected, **fields):
        with self.store.connect() as conn:
            conn.execute('BEGIN IMMEDIATE')
            run = self._read(conn, job_id, run_id)
            if run and run['status'] in expected:
                run.update(fields)
                self._write(conn, run)

    def _claim(self, job_id, run_id):
        def action(conn, job):
            run = self._read(conn, job_id, run_id)
            if run is None or run['status'] != 'queued':
                return None
            if not self._current(job, run):
                run.update(status='cancelled', failure_code='input_changed_before_request', finished_at=now(),
                           error='The approved input changed while this run was queued. No extraction request was sent.')
                self._write(conn, run)
                return None
            run.update(status='processing', started_at=now())
            self._write(conn, run)
            return run
        return self.reviews._run(job_id, action)

    def process(self, job_id, run_id):
        started = perf_counter()
        try:
            run = self._claim(job_id, run_id)
            if run is None:
                return
            source = run['input_snapshot']['english_text']
            if (text_hash(source) != run['input_snapshot']['english_sha256']
                    or text_hash(encoded(run['request'])) != run['request_sha256']):
                raise ExtractionError('snapshot_integrity')
            response, metadata = request_once(run['request'], self.api_key, transport=self.transport)
            raw_text = response.content.decode('utf-8', errors='replace').replace(self.api_key, '[REDACTED]')
            evidence = {'raw_response_text': raw_text, 'metadata': metadata}
            try:
                raw = load_json(raw_text)
                evidence['raw_response'] = raw
                if isinstance(raw, dict):
                    metadata.update(usage=raw.get('usage'), returned_model=raw.get('model'))
            except ValueError:
                pass
            # Commit raw evidence before attempting schema/quote interpretation.
            self._update(job_id, run_id, expected={'processing'}, **evidence)
            derived_details = []
            content, _ = parse_response(response, source, derived_details=derived_details)
            self._update(job_id, run_id, expected={'processing'},
                         derived_missing_details=derived_details)
            draft = ClinicalDraft.model_validate({
                'schema_version': '1.0', 'status': 'draft', 'content': content.model_dump(),
                'provenance': {'job_id': job_id, 'transcript_revision': run['input_snapshot']['revision'],
                               'input_kind': 'approved_english_translation', 'input_sha256': text_hash(source),
                               'extractor': MODEL, 'prompt_version': run['prompt_version']}})
            draft.validate_source(source)

            def finish(conn, job):
                current = self._read(conn, job_id, run_id)
                if current is None or current['status'] != 'processing':
                    return
                conn.execute('INSERT INTO clinical_draft_revisions VALUES (?, ?, ?, ?, ?)',
                             (run_id, job_id, 1, now(), encoded(draft.model_dump())))
                current.update(status='completed', finished_at=now(),
                               elapsed_seconds=round(perf_counter() - started, 3))
                self._write(conn, current)
            self.reviews._run(job_id, finish)
        except Exception as exc:
            code = (str(exc) if isinstance(exc, ExtractionError) else
                    'schema_invalid' if isinstance(exc, ValidationError) else
                    'connection_or_timeout' if isinstance(exc, httpx.RequestError) else 'processing_failed')
            self._update(job_id, run_id, expected=ACTIVE, status='failed', failure_code=code,
                         error='Clinical extraction did not produce a validated draft. Inspect the saved run before explicitly retrying; a request may have been billed.',
                         finished_at=now(), elapsed_seconds=round(perf_counter() - started, 3))
