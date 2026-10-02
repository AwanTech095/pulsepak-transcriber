"""Gemini audio adapter. Credentials remain on the application server."""

import base64
import json
import mimetypes
from pathlib import Path
from time import perf_counter, sleep
from urllib.parse import urlparse

import httpx

MODEL = "gemini-3.8-flash"
BASE = "https://generativelanguage.googleapis.com"
INLINE_LIMIT = 14_000_000  # base64 expansion remains under the 20 MB inline request limit.


class ProviderError(Exception):
    pass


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


def normalize_output(document, duration):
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
    return {
        "provider": "gemini", "model": MODEL, "original_text": original.strip(),
        "english_text": english.strip(), "segments": [], "audio_seconds": duration,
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
            raise ProviderError(messages.get(response.status_code, "Gemini could not complete this request."))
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
        mime = {".mp3": "audio/mpeg", ".mpga": "audio/mpeg", ".mpeg": "audio/mpeg",
                ".mp4": "audio/mp4", ".m4a": "audio/mp4", ".wav": "audio/wav",
                ".webm": "audio/webm", ".ogg": "audio/ogg", ".flac": "audio/flac"}.get(
                    path.suffix.lower(), mimetypes.guess_type(path.name)[0] or "application/octet-stream")
        prompt = (
            "Transcribe all audible speech in its original language and script, then give a faithful English "
            "translation. The audio may contain Urdu, Pakistani Punjabi, English, or mixed speech. "
            "Preserve names, numbers, medical terms, negation, and uncertainty. Do not summarize, diagnose, "
            "or invent missing words. Use [unclear] when needed. Return only the requested JSON fields."
        )
        if language:
            prompt += " Expected input language hint: " + {"ur": "Urdu", "pa": "Pakistani Punjabi", "en": "English"}[language] + "."
        schema = {"type": "object", "properties": {
            "original_transcript": {"type": "string"},
            "english_translation": {"type": "string"}},
            "required": ["original_transcript", "english_translation"]}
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
                response = self._request(client, "POST", BASE + "/v1beta/interactions", json={
                    "model": MODEL,
                    "input": [{"type": "text", "text": prompt}, audio_part],
                    "response_format": {"type": "text", "mime_type": "application/json", "schema": schema},
                })
                try:
                    result = normalize_output(response.json(), duration)
                except ValueError as exc:
                    raise ProviderError("Gemini returned an invalid response.") from exc
            finally:
                if remote_name:
                    try:
                        client.delete(BASE + "/v1beta/" + remote_name, timeout=20)
                    except httpx.HTTPError:
                        pass  # Provider retention still applies if cleanup fails.
        result["timings"] = {"total_seconds": round(perf_counter() - started, 3)}
        return result
