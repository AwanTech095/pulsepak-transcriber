"""Local development API for the doctor workflow. Bind to loopback only."""

import hashlib
import os
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, PlainTextResponse
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from colab_worker import EXTENSIONS
from transcriber.store import Store
from whisper_service.engine import AudioTooLong, InvalidAudio, decode_audio
from .gemini import GeminiTranscriber, ProviderError

ROOT = Path(__file__).resolve().parents[2]
MAX_BYTES = 25_000_000
MAX_SECONDS = 3600


class Review(BaseModel):
    original_text: str = Field(max_length=500_000)
    english_text: str = Field(max_length=500_000)
    approved: bool = False


async def read_bounded(request: Request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Recording exceeds 25 MB.")
        body.extend(chunk)
    if not body:
        raise HTTPException(400, "Choose a nonempty recording.")
    return bytes(body)


def create_app(data_dir: Path | None = None, provider=None):
    store = Store(data_dir or ROOT / "data" / "main_app")
    provider = provider or GeminiTranscriber(os.getenv("GEMINI_API_KEY", "").strip())
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="gemini-job")
    lock = threading.Lock()

    @asynccontextmanager
    async def lifespan(app):
        yield
        await run_in_threadpool(pool.shutdown, wait=True)

    app = FastAPI(title="PulsePak development API", lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])
    app.add_middleware(CORSMiddleware, allow_origins=["http://127.0.0.1:5173", "http://localhost:5173"],
                       allow_methods=["GET", "POST", "PUT"], allow_headers=["Content-Type"])

    def get_job(job_id: UUID):
        job = store.get(str(job_id))
        if job is None:
            raise HTTPException(404, "Recording not found.")
        return job

    def path_for(job):
        return store.root / (job["id"] + job["extension"])

    def process(job_id):
        with lock:
            job = store.get(job_id)
            if not job or job["status"] != "queued":
                return
            job["status"] = "processing"
            store.save(job)
        try:
            result = provider.transcribe(path_for(job), job["language"], job["audio_seconds"])
            job.update(status="needs_review", result=result,
                       corrected_original=result["original_text"],
                       corrected_english=result["english_text"], error=None)
        except ProviderError as exc:
            job.update(status="failed", error=str(exc))
        except Exception:
            job.update(status="failed", error="Processing failed. The provider may have processed the request; no automatic retry was made.")
        with lock:
            store.save(job)

    @app.get("/api/config")
    def config():
        return {"provider": "gemini", "model": "gemini-3.8-flash",
                "configured": bool(provider.api_key), "max_bytes": MAX_BYTES,
                "max_seconds": MAX_SECONDS, "development_only": True}

    @app.get("/api/jobs")
    def list_jobs():
        return store.list()

    @app.get("/api/jobs/{job_id}")
    def job_detail(job_id: UUID):
        return get_job(job_id)

    @app.post("/api/recordings/{recording_id}", status_code=201)
    async def upload(recording_id: UUID, request: Request, filename: str,
                     language: str | None = None):
        name = filename.replace("\\", "/").split("/")[-1]
        extension = Path(name).suffix.lower()
        if extension not in EXTENSIONS or len(name) > 200:
            raise HTTPException(415, "Choose a supported audio file.")
        if language not in {None, "ur", "pa", "en"}:
            raise HTTPException(422, "Choose Urdu, Punjabi, English, or automatic language.")
        content = await read_bounded(request)
        digest = hashlib.sha256(content).hexdigest()
        with lock:
            existing = store.get(str(recording_id))
            if existing:
                if existing["audio_sha256"] != digest:
                    raise HTTPException(409, "This recording ID belongs to different audio.")
                return existing
        target = store.root / (str(recording_id) + extension)
        target.write_bytes(content)
        try:
            audio = await run_in_threadpool(decode_audio, target, MAX_SECONDS)
            duration = len(audio) / 16000
        except (InvalidAudio, AudioTooLong) as exc:
            target.unlink(missing_ok=True)
            raise HTTPException(422, str(exc)) from None
        except BaseException:
            target.unlink(missing_ok=True)
            raise
        job = {"id": str(recording_id), "filename": name, "extension": extension,
               "language": language, "audio_sha256": digest, "audio_seconds": duration,
               "created_at": datetime.now(timezone.utc).isoformat(),
               "status": "queued" if provider.api_key else "awaiting_provider",
               "result": None, "corrected_original": None, "corrected_english": None,
               "approved_at": None, "error": None}
        with lock:
            existing = store.get(str(recording_id))
            if existing:
                if existing["audio_sha256"] != digest:
                    raise HTTPException(409, "This recording ID belongs to different audio.")
                return existing
            store.save(job)
            if provider.api_key:
                pool.submit(process, job["id"])
        return job

    @app.post("/api/jobs/{job_id}/process")
    def start_processing(job_id: UUID):
        if not provider.api_key:
            raise HTTPException(409, "Set GEMINI_API_KEY on the backend first.")
        with lock:
            job = get_job(job_id)
            if job["status"] not in {"awaiting_provider", "failed"}:
                raise HTTPException(409, "This job cannot be processed again in its current state.")
            job["status"] = "queued"
            job["error"] = None
            store.save(job)
            pool.submit(process, job["id"])
        return job

    @app.get("/api/jobs/{job_id}/audio")
    def audio(job_id: UUID):
        job = get_job(job_id)
        return FileResponse(path_for(job), filename=job["filename"],
                            content_disposition_type="inline")

    @app.put("/api/jobs/{job_id}/review")
    def save_review(job_id: UUID, review: Review):
        with lock:
            job = get_job(job_id)
            if job["status"] not in {"needs_review", "approved"}:
                raise HTTPException(409, "Wait for a result before reviewing.")
            job["corrected_original"] = review.original_text
            job["corrected_english"] = review.english_text
            job["status"] = "approved" if review.approved else "needs_review"
            job["approved_at"] = datetime.now(timezone.utc).isoformat() if review.approved else None
            store.save(job)
        return job

    @app.get("/api/jobs/{job_id}/export.txt")
    def export_text(job_id: UUID):
        job = get_job(job_id)
        if job["status"] not in {"needs_review", "approved"}:
            raise HTTPException(409, "No transcript is available yet.")
        text = ("Original transcript\n\n" + (job["corrected_original"] or "") +
                "\n\nEnglish translation\n\n" + (job["corrected_english"] or "") + "\n")
        return PlainTextResponse(text, headers={"Content-Disposition":
                                 f'attachment; filename="{job_id}.txt"'})

    return app
