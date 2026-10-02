"""Authenticated, bounded, single-inference HTTP service."""

import logging
import secrets
import tempfile
from pathlib import Path
from threading import Lock
from time import perf_counter
from typing import Literal
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from .engine import AudioTooLong, InvalidAudio, WhisperEngine
from .settings import Settings

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None, engine=None) -> FastAPI:
    settings = settings or Settings.from_env()
    engine = engine if engine is not None else WhisperEngine(settings)
    app = FastAPI(title="PulsePak Whisper Service", docs_url=None, redoc_url=None, openapi_url=None)
    bearer = HTTPBearer(auto_error=False)
    inference_lock = Lock()

    def authenticate(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)):
        supplied = credentials.credentials if credentials else ""
        if not secrets.compare_digest(supplied.encode("utf-8"), settings.token.encode("ascii")):
            raise HTTPException(401, "Invalid or missing service token.", headers={"WWW-Authenticate": "Bearer"})

    @app.get("/health", dependencies=[Depends(authenticate)])
    def health():
        return {
            "status": "ok",
            "model": "whisper-large-v3-turbo",
            "model_loaded": engine.loaded,
            "device": settings.device,
            "busy": inference_lock.locked(),
            "limits": {"upload_bytes": settings.max_upload_bytes, "audio_seconds": settings.max_audio_seconds},
        }

    @app.post("/transcriptions", dependencies=[Depends(authenticate)])
    async def transcribe(request: Request, language: Literal["auto", "pa", "ur", "en"] = "auto"):
        # Raw binary bodies avoid multipart buffering before authentication/size checks.
        content_type = request.headers.get("content-type", "").split(";")[0].strip().lower()
        if not (content_type.startswith("audio/") or content_type in {"application/octet-stream", "video/mp4", "video/webm"}):
            raise HTTPException(415, "Send the audio as a raw binary body, not multipart or JSON.")
        length = request.headers.get("content-length")
        if length is not None:
            try:
                length = int(length)
            except ValueError:
                raise HTTPException(400, "Invalid Content-Length.") from None
            if length < 0:
                raise HTTPException(400, "Invalid Content-Length.")
            if length > settings.max_upload_bytes:
                raise HTTPException(413, "Recording exceeds the upload size limit.")
        if not inference_lock.acquire(blocking=False):
            raise HTTPException(429, "The GPU worker is busy. Retry later.", headers={"Retry-After": "10"})
        request_id = uuid4().hex
        started = perf_counter()
        try:
            with tempfile.TemporaryDirectory(prefix="pulsepak-", dir=settings.temp_root) as directory:
                path = Path(directory) / "audio.bin"
                size = 0
                with path.open("wb") as target:
                    async for chunk in request.stream():
                        size += len(chunk)
                        if size > settings.max_upload_bytes:
                            raise HTTPException(413, "Recording exceeds the upload size limit.")
                        target.write(chunk)
                if not size:
                    raise HTTPException(400, "The recording is empty.")
                result = await run_in_threadpool(engine.transcribe, path, None if language == "auto" else language)
                result["request_id"] = request_id
                result["timings"]["request_seconds"] = round(perf_counter() - started, 3)
                return result
        except AudioTooLong as exc:
            raise HTTPException(413, str(exc)) from None
        except InvalidAudio as exc:
            raise HTTPException(422, str(exc)) from None
        except HTTPException:
            raise
        except Exception as exc:
            # Avoid recording transcripts, audio, file paths, or secrets in error logs.
            logger.error("Transcription failed: request_id=%s error_type=%s", request_id, type(exc).__name__)
            raise HTTPException(503, {"message": "Transcription unavailable; inspect worker configuration.", "request_id": request_id}) from None
        finally:
            inference_lock.release()

    return app
