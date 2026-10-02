"""Single-user local app. Run one process on 127.0.0.1, never a public host."""

import hashlib
import io
import json
import os
import secrets
import threading
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.trustedhost import TrustedHostMiddleware

from colab_worker import EXTENSIONS, MAX_BYTES, MAX_SECONDS
from whisper_service.engine import AudioTooLong, InvalidAudio, decode_audio
from .providers import OpenAITranscriber, ProviderError
from .store import Store

PROJECT = Path(__file__).resolve().parents[2]


class Segment(BaseModel):
    start: float = Field(ge=0, allow_inf_nan=False)
    end: float = Field(ge=0, allow_inf_nan=False)
    text: str = Field(max_length=100_000)


class ColabResult(BaseModel):
    model_config = ConfigDict(extra="ignore")
    provider: Literal["manual_colab"]
    model: Literal["whisper-large-v3-turbo", "whisper-large-v3"]
    task: Literal["transcribe", "translate"] = "transcribe"
    source_language: str | None = Field(default=None, max_length=20)
    text: str = Field(max_length=500_000)
    language: str | None = Field(default=None, max_length=20)
    segments: list[Segment] = Field(default_factory=list, max_length=5000)
    audio_seconds: float = Field(gt=0, le=MAX_SECONDS, allow_inf_nan=False)
    timings: dict[str, float] = Field(default_factory=dict)


class ImportResult(BaseModel):
    schema_version: Literal[1]
    job_id: UUID
    audio_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    result: ColabResult


async def bounded_body(request, limit):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > limit:
            raise HTTPException(413, "Upload is too large.")
        body.extend(chunk)
    return bytes(body)


def create_app(data_dir: Path | None = None, provider=None):
    store = Store(data_dir or PROJECT / "data" / "workspace")
    provider = provider or OpenAITranscriber(os.getenv("OPENAI_API_KEY", "").strip())
    token = secrets.token_urlsafe(32)
    lock = threading.Lock()
    pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="transcription")

    @asynccontextmanager
    async def lifespan(app):
        yield
        await run_in_threadpool(pool.shutdown, wait=True)

    app = FastAPI(title="PulsePak local workspace", docs_url=None, redoc_url=None,
                  openapi_url=None, lifespan=lifespan)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"])

    @app.middleware("http")
    async def local_access(request, call_next):
        origin = request.headers.get("origin")
        if origin and origin != str(request.base_url).rstrip("/"):
            return JSONResponse({"detail": "Use the local app page."}, status_code=403)
        if request.url.path.startswith("/api/") and not secrets.compare_digest(
            request.headers.get("x-pulsepak-token", ""), token
        ):
            return JSONResponse({"detail": "Refresh the app page to reconnect."}, status_code=401)
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    def find_job(job_id):
        job = store.get(str(job_id))
        if job is None:
            raise HTTPException(404, "Job not found.")
        return job

    def audio_path(job):
        return store.root / (job["id"] + job["extension"])

    def process_openai(job):
        with lock:
            job.update(status="processing")
            store.save(job)
        try:
            result = provider.transcribe(audio_path(job), job["language"], job["audio_seconds"])
            job.update(status="completed", result=result, corrected_text=result["text"])
        except ProviderError as exc:
            job.update(status="failed", error=str(exc))
        except Exception:
            job.update(status="failed", error="Processing failed. No automatic retry was made; a paid request may have completed.")
        with lock:
            store.save(job)

    @app.get("/")
    def index():
        html = (Path(__file__).parent / "index.html").read_text(encoding="utf-8")
        return HTMLResponse(html.replace("__SESSION_TOKEN__", token))

    @app.get("/api/config")
    def config():
        return {"openai_configured": bool(provider.api_key), "max_bytes": MAX_BYTES,
                "max_seconds": MAX_SECONDS}

    @app.get("/api/jobs")
    def jobs():
        return [{k: v for k, v in job.items() if k not in {"result", "corrected_text"}} for job in store.list()]

    @app.post("/api/jobs", status_code=201)
    async def create_job(request: Request, filename: str,
                         provider_name: Literal["manual_colab", "openai"] = "manual_colab",
                         language: Literal["auto", "ur", "pa", "en"] = "auto"):
        name = filename.replace("\\", "/").split("/")[-1]
        extension = Path(name).suffix.lower()
        if extension not in EXTENSIONS or len(name) > 200:
            raise HTTPException(415, "Choose a supported audio file.")
        if provider_name == "openai" and not provider.api_key:
            raise HTTPException(409, "OpenAI is not configured. Restart with --openai or set OPENAI_API_KEY.")
        body = await bounded_body(request, MAX_BYTES)
        if not body:
            raise HTTPException(400, "Choose a non-empty recording.")
        job_id = str(uuid4())
        path = store.root / (job_id + extension)
        path.write_bytes(body)
        try:
            audio = await run_in_threadpool(decode_audio, path, MAX_SECONDS)
            duration = len(audio) / 16000
        except (InvalidAudio, AudioTooLong) as exc:
            path.unlink(missing_ok=True)
            raise HTTPException(422, str(exc)) from None
        except BaseException:
            path.unlink(missing_ok=True)
            raise
        job = {"id": job_id, "filename": name, "extension": extension,
               "provider": provider_name, "language": None if language == "auto" else language,
               "status": "awaiting_colab" if provider_name == "manual_colab" else "queued",
               "created_at": datetime.now(timezone.utc).isoformat(),
               "audio_sha256": hashlib.sha256(body).hexdigest(), "audio_seconds": duration,
               "result": None, "corrected_text": None, "error": None}
        with lock:
            if provider_name == "openai" and any(j["status"] in {"queued", "processing"} for j in store.list()):
                path.unlink(missing_ok=True)
                raise HTTPException(409, "Wait for the current OpenAI job to finish.")
            store.save(job)
            if provider_name == "openai":
                pool.submit(process_openai, dict(job))
        return job

    @app.get("/api/jobs/{job_id}")
    def job_detail(job_id: UUID):
        return find_job(job_id)

    @app.get("/api/jobs/{job_id}/audio")
    def audio(job_id: UUID):
        job = find_job(job_id)
        return FileResponse(audio_path(job), filename=job["filename"], content_disposition_type="inline")

    @app.get("/api/jobs/{job_id}/bundle")
    def bundle(job_id: UUID):
        job = find_job(job_id)
        if job["provider"] != "manual_colab":
            raise HTTPException(409, "This job uses OpenAI.")
        name = "audio" + job["extension"]
        manifest = {"schema_version": 1, "job_id": job["id"], "audio_file": name,
                    "audio_sha256": job["audio_sha256"], "language": job["language"]}
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("job.json", json.dumps(manifest))
            archive.write(audio_path(job), name)
        return Response(buffer.getvalue(), media_type="application/zip",
                        headers={"Content-Disposition": f'attachment; filename="{job_id}.zip"'})

    @app.get("/api/notebook")
    def notebook():
        return FileResponse(PROJECT / "notebooks" / "manual_colab.ipynb", filename="pulsepak_manual_colab.ipynb")

    @app.post("/api/jobs/{job_id}/result")
    async def import_result(job_id: UUID, request: Request):
        body = await bounded_body(request, 2_000_000)
        try:
            envelope = ImportResult.model_validate_json(body)
        except ValidationError:
            raise HTTPException(422, "Choose the result JSON downloaded from the PulsePak notebook.") from None
        with lock:
            job = find_job(job_id)
            if job["provider"] != "manual_colab" or job["status"] != "awaiting_colab":
                raise HTTPException(409, "This job is not awaiting a Colab result.")
            if envelope.job_id != job_id or envelope.audio_sha256 != job["audio_sha256"]:
                raise HTTPException(409, "This result belongs to a different recording or job.")
            result = envelope.result.model_dump()
            if abs(result["audio_seconds"] - job["audio_seconds"]) > 0.1 or any(
                s["end"] < s["start"] or s["end"] > job["audio_seconds"] + 1 for s in result["segments"]
            ):
                raise HTTPException(422, "Result duration or timestamps do not match the recording.")
            # Reject non-finite timing values as JSONResponse cannot serialize them.
            import math
            if any(not math.isfinite(v) or v < 0 for v in result["timings"].values()):
                raise HTTPException(422, "Invalid timing metadata.")
            job.update(status="completed", result=result, corrected_text=result["text"])
            store.save(job)
        return job

    @app.put("/api/jobs/{job_id}/correction")
    async def correct(job_id: UUID, request: Request):
        body = await bounded_body(request, 1_000_000)
        try:
            text = body.decode("utf-8")
        except UnicodeDecodeError:
            raise HTTPException(422, "Transcript must be UTF-8 text.") from None
        with lock:
            job = find_job(job_id)
            if job["status"] != "completed":
                raise HTTPException(409, "Wait for a completed transcript.")
            job["corrected_text"] = text
            store.save(job)
        return {"saved": True}

    @app.delete("/api/jobs/{job_id}")
    def delete(job_id: UUID):
        with lock:
            job = find_job(job_id)
            if job["status"] in {"queued", "processing"}:
                raise HTTPException(409, "Wait for processing to finish before deleting.")
            audio_path(job).unlink(missing_ok=True)
            store.delete(job["id"])
        return {"deleted": True}

    return app
