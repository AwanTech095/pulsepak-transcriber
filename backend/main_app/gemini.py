"""Gemini audio adapter. Credentials remain on the application server."""

import base64
import json
import mimetypes
import random
import re
import tempfile
import wave
from pathlib import Path
from time import perf_counter, sleep
from urllib.parse import urlparse

import httpx
import numpy as np

from whisper_service.engine import decode_audio

MODEL = "gemini-3.8-flash"
FALLBACK_MODELS = (MODEL, "gemini-3.7-flash", "gemini-3.5-flash")
RETRIES_PER_MODEL = 3
BASE = "https://generativelanguage.googleapis.com"
INLINE_LIMIT = 14_000_000  # base64 expansion remains under the 20 MB inline request limit.


class ProviderError(Exception):
    def __init__(self, message, status_code=None):
        super().__init__(message)
        self.status_code = status_code


def extract_output_text(document):
    if isinstance(document.get("output_text"), str):
        return document["output_text"]
    for step in reversed(document.get("steps", [])):
        if step.get("type") != "model_output":
            continue
        content = step.get("content", [])
        if isinstance(content, list):
            text = "".join(item.get("text", "") for item in content if isinstance(item, dict))
            if text:
                return text
    for item in reversed(document.get("outputs", [])):
        if item.get("type") == "text" and isinstance(item.get("text"), str):
            return item["text"]
    raise ProviderError("Gemini returned no readable transcript.")


def normalize_output(document, duration, model=MODEL):
    try:
        value = json.loads(extract_output_text(document))
        original = value["original_transcript"]
        english = value["english_translation"]
        if not isinstance(original, str) or not isinstance(english, str):
            raise ValueError()
        if len(original) > 500_000 or len(english) > 500_000:
            raise ValueError()
    except (ValueError, KeyError, TypeError) as exc:
        raise ProviderError("Gemini returned an invalid transcript format.") from exc
    speaker_turns = []
    raw_turns = value.get("speaker_turns", [])
    if isinstance(raw_turns, list):
        for turn in raw_turns[:10_000]:
            if not isinstance(turn, dict):
                continue
            speaker_id, text = turn.get("speaker_id"), turn.get("text")
            if isinstance(speaker_id, str) and isinstance(text, str) and speaker_id.strip() and text.strip():
                speaker_turns.append({"speaker_id": speaker_id.strip()[:64], "text": text.strip()[:20_000]})
    speaker_roles = []
    raw_roles = value.get("speaker_roles", [])
    if isinstance(raw_roles, list):
        for entry in raw_roles[:20]:
            if not isinstance(entry, dict):
                continue
            speaker_id, role, evidence = (entry.get("speaker_id"), entry.get("role"), entry.get("evidence", ""))
            if not isinstance(speaker_id, str) or not speaker_id.strip():
                continue
            if not isinstance(role, str) or role not in {"doctor", "patient", "other", "unknown"}:
                role = "unknown"
            if not isinstance(evidence, str):
                evidence = ""
            speaker_roles.append({"speaker_id": speaker_id.strip()[:64], "role": role,
                                  "evidence": evidence.strip()[:500]})
    return {
        "provider": "gemini", "model": model, "original_text": original.strip(),
        "english_text": english.strip(), "segments": [], "audio_seconds": duration,
        "speaker_turns": speaker_turns, "speaker_roles": speaker_roles,
        "needs_review": True,
    }


class GeminiTranscriber:
    def __init__(self, api_key: str, transport=None):
        self.api_key = api_key
        self.transport = transport

    def _request(self, client, method, url, **kwargs):
        try:
            response = client.request(method, url, **kwargs)
        except httpx.TimeoutException as exc:
            raise ProviderError("Gemini timed out; the request may have been processed. No automatic retry was made.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Gemini could not be reached. No automatic retry was made.") from exc
        if response.status_code >= 400:
            messages = {400: "Gemini rejected the recording or request.",
                        401: "Gemini rejected the API key.", 403: "Gemini access is not permitted for this API key.",
                        429: "Gemini rate limit or quota was reached."}
            if response.status_code in messages:
                raise ProviderError(messages[response.status_code], response.status_code)
            # Keep provider diagnostics useful without exposing response bodies, audio, or credentials.
            try:
                provider_status = response.json().get("error", {}).get("status", "")
            except (ValueError, AttributeError):
                provider_status = ""
            if not isinstance(provider_status, str) or not re.fullmatch(r"[A-Z][A-Z_]{2,39}", provider_status):
                provider_status = ""
            detail = f" ({provider_status})" if provider_status else ""
            raise ProviderError(f"Gemini returned HTTP {response.status_code}{detail}. Retry manually if appropriate.",
                                response.status_code)
        return response

    def _upload_file(self, client, path, mime):
        response = self._request(
            client, "POST", BASE + "/upload/v1beta/files",
            headers={"X-Goog-Upload-Protocol": "resumable", "X-Goog-Upload-Command": "start",
                     "X-Goog-Upload-Header-Content-Length": str(path.stat().st_size),
                     "X-Goog-Upload-Header-Content-Type": mime},
            json={"file": {"display_name": "pulsepak-audio"}},
        )
        upload_url = response.headers.get("x-goog-upload-url", "")
        parsed = urlparse(upload_url)
        if parsed.scheme != "https" or parsed.hostname != "generativelanguage.googleapis.com":
            raise ProviderError("Gemini returned an invalid upload location.")
        with path.open("rb") as audio:
            response = self._request(
                client, "POST", upload_url,
                headers={"X-Goog-Upload-Offset": "0", "X-Goog-Upload-Command": "upload, finalize",
                         "Content-Type": mime}, content=audio.read(),
            )
        try:
            file = response.json()["file"]
            name, uri = file["name"], file["uri"]
            if not name.startswith("files/") or not uri.startswith("https://generativelanguage.googleapis.com/"):
                raise ValueError()
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("Gemini did not confirm the uploaded file.") from exc
        for _ in range(15):
            state = file.get("state", "ACTIVE")
            if state == "ACTIVE":
                return name, uri
            if state == "FAILED":
                raise ProviderError("Gemini could not process the uploaded audio.")
            sleep(2)
            file = self._request(client, "GET", BASE + "/v1beta/" + name).json()
        raise ProviderError("Gemini did not finish preparing the audio in time.")

    def transcribe(self, path: Path, language: str | None, duration: float) -> dict:
        if not self.api_key:
            raise ProviderError("Gemini is not configured. Set GEMINI_API_KEY on the backend.")
        if path.suffix.lower() == ".mp4":
            # The audio API accepts WAV but not audio/mp4. Extract the audio track
            # so an audio-only or video MP4 can use the same transcription path.
            samples = decode_audio(path, 3600)
            with tempfile.TemporaryDirectory(prefix="pulsepak-gemini-") as temporary:
                wav_path = Path(temporary) / "audio.wav"
                pcm = np.clip(samples * 32768, -32768, 32767).astype("<i2")
                with wave.open(str(wav_path), "wb") as audio:
                    audio.setnchannels(1)
                    audio.setsampwidth(2)
                    audio.setframerate(16000)
                    audio.writeframes(pcm.tobytes())
                return self._transcribe_audio(wav_path, language, duration)
        return self._transcribe_audio(path, language, duration)

    def _transcribe_audio(self, path: Path, language: str | None, duration: float) -> dict:
        mime = {".mp3": "audio/mp3", ".mpga": "audio/mpeg", ".mpeg": "audio/mpeg",
                ".m4a": "audio/m4a", ".wav": "audio/wav",
                ".webm": "audio/webm", ".ogg": "audio/ogg", ".flac": "audio/flac"}.get(
                    path.suffix.lower(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        prompt = (
            "Transcribe all audible speech in its original language and script, then give a faithful English "
            "translation. The audio may contain Urdu, Pakistani Punjabi, English, or mixed speech. "
            "Preserve names, numbers, medical terms, negation, and uncertainty. Do not summarize, diagnose, "
            "or invent missing words. Use [unclear] when needed. Also separate the conversation into ordered "
            "speaker turns and assign stable IDs (speaker_1, speaker_2, etc.) by first audible occurrence. "
            "Tentatively label each speaker doctor, patient, other, or unknown using only conversational evidence "
            "such as asking clinical questions, giving medical advice, or describing symptoms. Do not infer a role "
            "from voice pitch, perceived gender, accent, or stereotypes. If the evidence is insufficient, use unknown "
            "and explain briefly. Role labels are guesses for human review, not verified identities. "
            "Return only the requested JSON fields."
        )
        if language:
            prompt += " Expected input language hint: " + {"ur": "Urdu", "pa": "Pakistani Punjabi", "en": "English"}[language] + "."
        schema = {"type": "object", "properties": {
            "original_transcript": {"type": "string"},
            "english_translation": {"type": "string"},
            "speaker_turns": {"type": "array", "items": {"type": "object", "properties": {
                "speaker_id": {"type": "string"}, "text": {"type": "string"}},
                "required": ["speaker_id", "text"]}},
            "speaker_roles": {"type": "array", "items": {"type": "object", "properties": {
                "speaker_id": {"type": "string"},
                "role": {"type": "string", "enum": ["doctor", "patient", "other", "unknown"]},
                "evidence": {"type": "string"}},
                "required": ["speaker_id", "role", "evidence"]}}},
            "required": ["original_transcript", "english_translation", "speaker_turns", "speaker_roles"]}
        started = perf_counter()
        with httpx.Client(timeout=600, transport=self.transport,
                          headers={"x-goog-api-key": self.api_key}, follow_redirects=False) as client:
            remote_name = None
            try:
                if path.stat().st_size <= INLINE_LIMIT:
                    audio_part = {"type": "audio", "data": base64.b64encode(path.read_bytes()).decode("ascii"),
                                  "mime_type": mime}
                else:
                    remote_name, uri = self._upload_file(client, path, mime)
                    audio_part = {"type": "audio", "uri": uri, "mime_type": mime}
                response = None
                selected_model = None
                attempts = 0
                last_error = None
                for model in FALLBACK_MODELS:
                    for attempt in range(RETRIES_PER_MODEL):
                        attempts += 1
                        try:
                            response = self._request(client, "POST", BASE + "/v1beta/interactions", json={
                                "model": model,
                                "input": [{"type": "text", "text": prompt}, audio_part],
                                "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
                            })
                            selected_model = model
                            break
                        except ProviderError as exc:
                            if exc.status_code not in {429, 503}:
                                raise
                            last_error = exc
                            if attempt + 1 < RETRIES_PER_MODEL:
                                sleep(min(2 ** attempt, 8) + random.uniform(0, 0.25))
                    if response is not None:
                        break
                if response is None:
                    raise ProviderError(
                        f"Gemini returned HTTP {last_error.status_code} after {attempts} attempts across "
                        f"{len(FALLBACK_MODELS)} models. Try again later.", last_error.status_code) from last_error
                try:
                    result = normalize_output(response.json(), duration, selected_model)
                except ValueError as exc:
                    raise ProviderError("Gemini returned an invalid response.") from exc
                result["attempts"] = attempts
            finally:
                if remote_name:
                    try:
                        client.delete(BASE + "/v1beta/" + remote_name, timeout=20)
                    except httpx.HTTPError:
                        pass  # Provider retention still applies if cleanup fails.
        result["timings"] = {"total_seconds": round(perf_counter() - started, 3)}
        return result
