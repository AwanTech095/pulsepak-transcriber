"""Local development API for the doctor workflow. Bind to loopback only."""

import hashlib
import asyncio
import os
import sqlite3
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import ClientDisconnect

from colab_worker import EXTENSIONS
from transcriber.store import Store
from whisper_service.engine import AudioTooLong, InvalidAudio, decode_audio
from .config import load_openai_key
from .errors import ProviderError
from .openai_provider import OpenAITranscriber
from .reviews import Reviews
from .exports import export_filename, html_export, text_export
from .lifecycle import Lifecycle
from .runtime import StoreLease
from .diarization import SpeakerRuns, MODEL as DIARIZATION_MODEL
from .clinical_runs import ClinicalRuns
from .clinical_extraction import MODEL as EXTRACTION_MODEL
from .clinical_schema import ClinicalContent
from .fhir import FHIR_ID
from .fhir_publication import automatic_patient
from .consultations import init_consultations, recording_visit, start_consultation

ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 25_000_000
MAX_SECONDS = 3600


class Review(BaseModel):
    model_config = ConfigDict(extra='forbid')
    base_version: int = Field(ge=1, strict=True)
    original_text: str = Field(max_length=500_000)
    english_text: str = Field(max_length=500_000)


class Approval(BaseModel):
    model_config = ConfigDict(extra='forbid')
    base_version: int = Field(ge=1, strict=True)
    revision: int = Field(ge=1, strict=True)


class DeleteRecording(BaseModel):
    model_config = ConfigDict(extra='forbid')
    confirm: bool = Field(strict=True)
    base_version: int | None = Field(default=None, ge=1, strict=True)


class SpeakerRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    retry: bool = Field(default=False, strict=True)


class SpeakerRoles(BaseModel):
    model_config = ConfigDict(extra='forbid')
    run_id: UUID
    base_version: int = Field(ge=1, strict=True)
    roles: dict[str, str] = Field(max_length=100)


class ClinicalExtractionRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    base_version: int = Field(ge=1, strict=True)
    revision: int = Field(ge=1, strict=True)
    retry_run_id: UUID | None = None


class ClinicalReviewRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    base_version: int = Field(ge=1, strict=True)
    transcript_base_version: int = Field(ge=1, strict=True)
    content: ClinicalContent


class ClinicalApprovalRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    base_version: int = Field(ge=1, strict=True)
    transcript_base_version: int = Field(ge=1, strict=True)
    revision: int = Field(ge=1, strict=True)


class FhirPublicationRequest(ClinicalApprovalRequest):
    patient_id: str = Field(pattern=f'^{FHIR_ID}$')
    encounter_id: str = Field(pattern=f'^{FHIR_ID}$')


class ConsultationRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    name: str | None = Field(default=None, max_length=120)
    registration_id: str | None = Field(default=None, max_length=67)


async def read_bounded(request: Request):
    body = bytearray()
    try:
        async for chunk in request.stream():
            if len(body) + len(chunk) > MAX_BYTES:
                raise HTTPException(413, "Recording exceeds 25 MB.")
            body.extend(chunk)
    except ClientDisconnect:
        raise HTTPException(400, 'Upload was interrupted. No processing was queued; sync the same recording ID again.') from None
    if not body:
        raise HTTPException(400, "Choose a nonempty recording.")
    return bytes(body)


def create_app(data_dir: Path | None = None, provider=None):
    store = Store(data_dir or ROOT / "data" / "main_app", recover=False)
    init_consultations(store)
    reviews = Reviews(store)
    lifecycle = Lifecycle(store, recover=False)
    provider = provider or OpenAITranscriber(load_openai_key())
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="transcription-job")
    speakers = SpeakerRuns(store, lifecycle, pool, provider.api_key, getattr(provider, 'transport', None))
    clinical = ClinicalRuns(store, reviews, pool, provider.api_key, getattr(provider, 'transport', None))
    lock = threading.Lock()
    lease = StoreLease(store.root)
    decoding = asyncio.Semaphore(2)
    storage_warnings = set()
    warning_lock = threading.Lock()

    def cleanup_temporary(path):
        try:
            path.unlink(missing_ok=True)
        except OSError:
            with warning_lock:
                storage_warnings.add('Temporary upload cleanup failed. Check local storage permissions and restart after resolving them.')

    @asynccontextmanager
    async def lifespan(app):
        try:
            lease.acquire()
            store.recover_unfinished()
            lifecycle.recover_interrupted()
            speakers.recover()
            clinical.recover()
            for path in store.root.glob('.upload-*'):
                if path.parent == store.root and path.is_file() and not path.is_symlink():
                    cleanup_temporary(path)
            yield
        finally:
            await run_in_threadpool(pool.shutdown, wait=True)
            lease.release()

    app = FastAPI(title="PulsePak development API", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
                       allow_methods=["GET", "POST", "PUT", "DELETE"], allow_headers=["Content-Type"])

    def get_job(job_id: UUID):
        return reviews.get(str(job_id))

    def path_for(job):
        return lifecycle.audio_path(job)

    def process(job_id):
        with lock:
            job = store.get(job_id)
            if not job or job["status"] != "queued":
                return
            job["status"] = "processing"
            job['processing_stage'] = 'starting'
            job.setdefault('attempts', []).append({'number': len(job.get('attempts', [])) + 1,
                'status': 'processing', 'stage': 'starting', 'started_at': datetime.now(timezone.utc).isoformat(),
                'finished_at': None, 'error': None})
            attempt = job['attempts'][-1]
            started = perf_counter()
            store.save(job)
        try:
            if not path_for(job).is_file():
                raise ProviderError('Stored audio is missing. No provider request was sent. Saved transcript data is retained.')
            if job.get('audio_sha256') and hashlib.sha256(path_for(job).read_bytes()).hexdigest() != job['audio_sha256']:
                raise ProviderError('Stored audio differs from the uploaded recording. No provider request was sent; inspect the stored file before retrying.')
            if isinstance(provider, OpenAITranscriber):
                def checkpoint(stage, partial):
                    with lock:
                        job["processing_stage"] = stage
                        attempt['stage'] = stage
                        if partial is not None:
                            job["result"] = partial
                            if job.get("corrected_original") is None:
                                job["corrected_original"] = partial["original_text"]
                            if job.get("corrected_english") is None and partial["english_text"]:
                                job["corrected_english"] = partial["english_text"]
                        store.save(job)
                result = provider.transcribe(path_for(job), job["language"], job["audio_seconds"],
                                             checkpoint=checkpoint, previous_result=job.get("result"),
                                             original_filename=job["filename"])
            else:
                result = provider.transcribe(path_for(job), job["language"], job["audio_seconds"])
            job.update(status="needs_review", result=result,
                       corrected_original=result["original_text"],
                       corrected_english=result["english_text"], error=None, processing_stage='complete')
            attempt['stage'] = 'complete'
        except ProviderError as exc:
            job.update(status="failed", error=str(exc))
            attempt['provider_status_code'] = exc.status_code
        except Exception:
            job.update(status="failed", error="Processing failed. The provider may have processed the request; no automatic retry was made.")
        with lock:
            attempt.update(status='completed' if job['status'] == 'needs_review' else 'failed',
                           finished_at=datetime.now(timezone.utc).isoformat(), error=job.get('error'),
                           elapsed_seconds=round(perf_counter() - started, 3))
            if job['status'] == 'failed' and job.get('result'):
                stage = {'transcribing': 'transcription', 'translating': 'translation'}.get(job.get('processing_stage'))
                if stage:
                    job['result'].setdefault('stages', {})[stage] = 'failed'
            store.save(job)

    @app.get("/api/config")
    def config():
        with warning_lock:
            warnings = sorted(storage_warnings)
        return {"provider": getattr(provider, "provider_name", "custom"),
                "test_mode": bool(getattr(provider, "test_mode", False)),
                "model": getattr(provider, "model", "custom"),
                "translation_model": getattr(provider, "translation_model", None),
                "diarization_model": DIARIZATION_MODEL, "diarization_experimental": True,
                "clinical_extraction_model": EXTRACTION_MODEL, "clinical_schema_version": "1.0",
                "review_schema_version": 1,
                "retention_policy": 'manual_until_deleted', "automatic_expiry": False,
                "execution_mode": 'single_local_backend', "automatic_processing_retry": False,
                "synthetic_consultations": automatic_patient() is not None,
                "storage_warnings": warnings,
                "configured": bool(provider.api_key), "max_bytes": MAX_BYTES,
                "max_seconds": MAX_SECONDS, "development_only": True}

    @app.get("/api/jobs")
    def list_jobs():
        jobs = []
        for job in store.list():
            try:
                jobs.append(lifecycle.describe(reviews.get(job['id'])))
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
                # A confirmed deletion may finish between list and detail reads.
        return jobs

    @app.get("/api/jobs/{job_id}")
    def job_detail(job_id: UUID):
        return lifecycle.describe(get_job(job_id))

    @app.get('/api/jobs/{job_id}/diarization')
    def speaker_result(job_id: UUID):
        return speakers.get(str(job_id))

    @app.post('/api/jobs/{job_id}/diarize')
    def start_speakers(job_id: UUID, request: SpeakerRequest):
        return speakers.start(str(job_id), request.retry)

    @app.put('/api/jobs/{job_id}/diarization/roles')
    def assign_speakers(job_id: UUID, request: SpeakerRoles):
        return speakers.assign(str(job_id), str(request.run_id), request.base_version, request.roles)

    @app.post('/api/jobs/{job_id}/clinical-extraction')
    def start_clinical_extraction(job_id: UUID, request: ClinicalExtractionRequest):
        return clinical.start(str(job_id), request.base_version, request.revision,
                              str(request.retry_run_id) if request.retry_run_id else None)

    @app.get('/api/jobs/{job_id}/clinical-extraction')
    def clinical_result(job_id: UUID):
        return clinical.get(str(job_id))

    @app.get('/api/jobs/{job_id}/clinical-extraction/runs')
    def clinical_history(job_id: UUID):
        return clinical.history(str(job_id))

    @app.get('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}')
    def clinical_run(job_id: UUID, run_id: UUID):
        return clinical.get(str(job_id), str(run_id))

    @app.get('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/export.json')
    def download_clinical_initial(job_id: UUID, run_id: UUID):
        return Response(clinical.export(str(job_id), str(run_id), 'json'), media_type='application/json',
                        headers={'Content-Disposition': f'attachment; filename="clinical-initial-{job_id}-{run_id}.json"',
                                 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

    @app.get('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/experiment.zip')
    def download_clinical_experiment(job_id: UUID, run_id: UUID):
        return Response(clinical.export(str(job_id), str(run_id), 'zip'), media_type='application/zip',
                        headers={'Content-Disposition': f'attachment; filename="clinical-experiment-{job_id}-{run_id}.zip"',
                                 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

    @app.get('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/revisions')
    def clinical_revisions(job_id: UUID, run_id: UUID):
        return clinical.revisions(str(job_id), str(run_id))

    @app.put('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/review')
    def save_clinical_review(job_id: UUID, run_id: UUID, request: ClinicalReviewRequest):
        return clinical.save_review(str(job_id), str(run_id), request.base_version,
                                    request.transcript_base_version, request.content)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/approve')
    def approve_clinical_review(job_id: UUID, run_id: UUID, request: ClinicalApprovalRequest):
        return clinical.approve_review(str(job_id), str(run_id), request.base_version,
                                       request.transcript_base_version, request.revision)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/fhir/preview')
    def preview_fhir(job_id: UUID, run_id: UUID, request: FhirPublicationRequest):
        return clinical.preview_fhir(str(job_id), str(run_id), request.base_version,
                                     request.transcript_base_version, request.revision,
                                     request.patient_id, request.encounter_id)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/fhir/approve')
    def approve_fhir_draft(job_id: UUID, run_id: UUID, request: FhirPublicationRequest):
        return clinical.approve_fhir_draft(str(job_id), str(run_id), request.base_version,
                                           request.transcript_base_version, request.revision,
                                           request.patient_id, request.encounter_id)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/fhir/publish')
    def publish_fhir_draft(job_id: UUID, run_id: UUID, request: ClinicalApprovalRequest):
        return clinical.publish_fhir_draft(str(job_id), str(run_id), request.base_version,
                                           request.transcript_base_version, request.revision)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/fhir/automatic')
    def approve_and_publish_synthetic(job_id: UUID, run_id: UUID, request: ClinicalApprovalRequest):
        return clinical.approve_and_publish_synthetic(str(job_id), str(run_id), request.base_version,
                                                     request.transcript_base_version, request.revision)

    @app.post('/api/jobs/{job_id}/clinical-extraction/runs/{run_id}/fhir')
    def publish_fhir(job_id: UUID, run_id: UUID, request: FhirPublicationRequest):
        return clinical.publish_fhir(str(job_id), str(run_id), request.base_version,
                                     request.transcript_base_version, request.revision,
                                     request.patient_id, request.encounter_id)

    @app.post('/api/consultations/{recording_id}')
    def prepare_consultation(recording_id: UUID, request: ConsultationRequest):
        with lock:
            if lifecycle.deleted(str(recording_id)):
                raise HTTPException(410, 'Start a new consultation.')
            return start_consultation(store, str(recording_id), request.name, request.registration_id)

    def accept_upload(recording_id, name, extension, language, content, digest):
        temporary = None
        try:
            # Each request validates a private file; losing/conflicting requests
            # cannot overwrite or unlink another request's committed audio.
            with tempfile.NamedTemporaryFile(prefix='.upload-', suffix=extension,
                                             dir=store.root, delete=False) as staged:
                temporary = Path(staged.name)
                staged.write(content)
                staged.flush()
                os.fsync(staged.fileno())
            audio = decode_audio(temporary, MAX_SECONDS)
            duration = len(audio) / 16000
            job = {'id': str(recording_id), 'filename': name, 'extension': extension,
                   'language': language, 'audio_sha256': digest, 'audio_seconds': duration,
                   'created_at': datetime.now(timezone.utc).isoformat(),
                   'status': 'queued' if provider.api_key else 'awaiting_provider',
                   'processing_stage': 'queued' if provider.api_key else 'waiting', 'attempts': [],
                   'result': None, 'corrected_original': None, 'corrected_english': None,
                   'approved_at': None, 'error': None}
            with lock:
                if lifecycle.deleted(str(recording_id)):
                    raise HTTPException(410, 'This recording was deleted; the old ID cannot be uploaded again.')
                existing = store.get(str(recording_id))
                if existing:
                    if existing['audio_sha256'] != digest:
                        raise HTTPException(409, 'This recording ID belongs to different audio.')
                    return existing
                visit = recording_visit(store, str(recording_id))
                if visit:
                    job['consultation'] = visit
                target = path_for(job)
                if target.exists():
                    # A crash after file publication but before metadata commit
                    # can be resumed only with identical validated audio bytes.
                    if not target.is_file() or hashlib.sha256(target.read_bytes()).hexdigest() != digest:
                        raise HTTPException(409, 'Stored audio already exists for this ID. Use a new recording ID; existing audio was not changed.')
                else:
                    temporary.replace(target)
                store.save(job)
                if provider.api_key:
                    try:
                        pool.submit(process, job['id'])
                    except RuntimeError:
                        job.update(status='failed', error='Backend is stopping. Audio was saved; restart and retry processing manually.')
                        store.save(job)
                return job
        except (InvalidAudio, AudioTooLong) as exc:
            raise HTTPException(422, str(exc)) from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'Recording could not be fully saved. Check this recording ID before syncing it again; no automatic retry was made.') from None
        finally:
            if temporary is not None:
                cleanup_temporary(temporary)

    @app.post("/api/recordings/{recording_id}", status_code=201)
    async def upload(recording_id: UUID, request: Request, filename: str,
                     language: str | None = None):
        name = filename.replace("\\", "/").split("/")[-1]
        extension = Path(name).suffix.lower()
        if extension not in EXTENSIONS or len(name) > 200:
            raise HTTPException(415, "Choose a supported audio file.")
        if language not in {None, "ur", "pa", "en"}:
            raise HTTPException(422, "Choose Urdu, Punjabi, English, or automatic language.")
        if lifecycle.deleted(str(recording_id)):
            raise HTTPException(410, 'This recording was deleted. Remove the stale queued copy; use a new recording ID for an intentional new upload.')
        content = await read_bounded(request)
        digest = hashlib.sha256(content).hexdigest()
        with lock:
            if lifecycle.deleted(str(recording_id)):
                raise HTTPException(410, 'This recording was deleted; the old ID cannot be uploaded again.')
            existing = store.get(str(recording_id))
            if existing:
                if existing["audio_sha256"] != digest:
                    raise HTTPException(409, "This recording ID belongs to different audio.")
                return existing
        async with decoding:
            return await run_in_threadpool(accept_upload, recording_id, name, extension, language, content, digest)

    @app.post("/api/jobs/{job_id}/process")
    def start_processing(job_id: UUID):
        if not provider.api_key:
            raise HTTPException(409, "Configure the backend API key and restart the backend first.")
        with lock:
            job = get_job(job_id)
            if job["status"] not in {"awaiting_provider", "failed"}:
                raise HTTPException(409, "This job cannot be processed again in its current state.")
            if not lifecycle.describe(job)['audio_available']:
                raise HTTPException(409, 'Stored audio is missing. Processing cannot restart; saved transcript data is retained.')
            job["status"] = "queued"
            job['processing_stage'] = 'queued'
            job["error"] = None
            store.save(job)
            try:
                pool.submit(process, job["id"])
            except RuntimeError:
                job.update(status='failed', error='Backend is stopping. Restart and retry processing manually.')
                store.save(job)
                raise HTTPException(503, job['error']) from None
        return job

    @app.get("/api/jobs/{job_id}/audio")
    def audio(job_id: UUID):
        job = get_job(job_id)
        if job['status'] in {'deleting', 'cleanup_failed'}:
            raise HTTPException(410, 'Deletion has been requested for this recording.')
        if not lifecycle.describe(job)['audio_available']:
            raise HTTPException(404, 'Stored audio is missing. Saved transcripts and exports remain available.')
        return FileResponse(path_for(job), filename=job["filename"],
                            content_disposition_type="inline", headers={'Cache-Control': 'no-store'})

    @app.delete('/api/jobs/{job_id}')
    def delete_recording(job_id: UUID, deletion: DeleteRecording):
        if not deletion.confirm:
            raise HTTPException(422, 'Confirm deletion of this recording, transcripts and history first.')
        with lock:
            return lifecycle.delete(str(job_id), deletion.base_version)

    @app.put("/api/jobs/{job_id}/review")
    def save_review(job_id: UUID, review: Review):
        return lifecycle.describe(reviews.save(str(job_id), review.base_version, review.original_text, review.english_text))

    @app.post('/api/jobs/{job_id}/approve')
    def approve_review(job_id: UUID, approval: Approval):
        return lifecycle.describe(reviews.approve(str(job_id), approval.base_version, approval.revision))

    @app.get('/api/jobs/{job_id}/revisions')
    def review_history(job_id: UUID):
        return reviews.history(str(job_id))

    @app.get("/api/jobs/{job_id}/export.txt")
    def export_text(job_id: UUID, revision: int | None = Query(default=None, ge=1),
                    base_version: int | None = Query(default=None, ge=1)):
        snapshot = reviews.export_snapshot(str(job_id), revision, base_version)
        return Response(text_export(snapshot), media_type='text/plain; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{export_filename(snapshot, "txt")}"',
                                 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff'})

    @app.get('/api/jobs/{job_id}/export.html')
    def export_html(job_id: UUID, revision: int | None = Query(default=None, ge=1),
                    base_version: int | None = Query(default=None, ge=1)):
        snapshot = reviews.export_snapshot(str(job_id), revision, base_version)
        return Response(html_export(snapshot), media_type='text/html; charset=utf-8',
                        headers={'Content-Disposition': f'attachment; filename="{export_filename(snapshot, "html")}"',
                                 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff',
                                 'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; frame-ancestors 'none'"})

    return app
