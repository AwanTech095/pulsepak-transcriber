"""Paid calls are explicit, server-side, and never automatically retried."""

from pathlib import Path
from time import perf_counter

import httpx


class ProviderError(Exception):
    pass


class OpenAITranscriber:
    def __init__(self, api_key: str, transport=None):
        self.api_key = api_key
        self.transport = transport

    def transcribe(self, path: Path, language: str | None, duration: float) -> dict:
        if not self.api_key:
            raise ProviderError("OpenAI is not configured. Set OPENAI_API_KEY and restart the app.")
        fields = {"model": "gpt-4o-transcribe", "response_format": "json"}
        if language:
            fields["language"] = language
        started = perf_counter()
        try:
            with httpx.Client(timeout=180, transport=self.transport, follow_redirects=False) as client:
                with path.open("rb") as audio:
                    response = client.post(
                        "https://api.openai.com/v1/audio/transcriptions",
                        headers={"Authorization": f"Bearer {self.api_key}"},
                        data=fields,
                        files={"file": (path.name, audio, "application/octet-stream")},
                    )
        except httpx.TimeoutException:
            raise ProviderError("OpenAI timed out; processing and billing may still have occurred. No automatic retry was made.") from None
        except httpx.HTTPError:
            raise ProviderError("Could not reach OpenAI. No automatic retry was made.") from None
        messages = {
            401: "OpenAI rejected the API key. Check it and restart the app.",
            403: "This OpenAI project does not have access to the requested model.",
            429: "OpenAI quota or rate limit reached. Check project billing and limits.",
            400: "OpenAI rejected the recording or language setting.",
            413: "OpenAI rejected the recording size.",
        }
        if response.status_code != 200:
            raise ProviderError(messages.get(response.status_code, "OpenAI could not complete this request. No automatic retry was made."))
        try:
            text = response.json()["text"]
            if not isinstance(text, str):
                raise ValueError()
        except (ValueError, KeyError, TypeError):
            raise ProviderError("OpenAI returned an invalid result. No automatic retry was made.") from None
        return {
            "provider": "openai", "model": "gpt-4o-transcribe", "text": text,
            "language": language, "segments": [], "audio_seconds": duration,
            "timings": {"transcription_seconds": round(perf_counter() - started, 3)},
        }
