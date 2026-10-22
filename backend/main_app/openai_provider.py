"""First OpenAI app milestone: whole-recording source plus faithful English."""

from copy import deepcopy
import hashlib
from pathlib import Path
import re
from time import perf_counter

import httpx

from check_openai_transcription import PROMPT_PATH as SOURCE_PROMPT, transcribe_once
from check_transcript_translation import PROMPT_PATH as ENGLISH_PROMPT, parse_translation, translate_once
from .errors import ProviderError

MODEL = "gpt-4o-transcribe"
TRANSLATION_MODEL = "gpt-4.1-mini"


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class OpenAITranscriber:
    provider_name = "openai"
    model = MODEL
    translation_model = TRANSLATION_MODEL

    def __init__(self, api_key, transport=None):
        self.api_key = api_key
        self.transport = transport

    def transcribe(self, path: Path, language, duration, *, checkpoint=None, previous_result=None,
                   original_filename=None):
        if not self.api_key:
            raise ProviderError("Set OPENAI_API_KEY in backend/.env and restart the backend.")
        started = perf_counter()
        stage = "transcription"
        source_prompt = SOURCE_PROMPT.read_text(encoding="utf-8").strip()
        english_prompt = ENGLISH_PROMPT.read_text(encoding="utf-8").strip()
        audio_hash = hashlib.sha256(path.read_bytes()).hexdigest()

        def persist(current_stage, result):
            if checkpoint:
                checkpoint(current_stage, deepcopy(result))

        try:
            prior = previous_result or {}
            evidence = prior.get("provider_outputs", {}).get("transcription", {})
            reusable = (prior.get("provider") == "openai" and prior.get("model") == MODEL
                        and prior.get("input_audio_sha256") == audio_hash
                        and evidence.get("prompt_sha256") == text_hash(source_prompt)
                        and isinstance(prior.get("original_text"), str) and prior["original_text"].strip()
                        and evidence.get("raw_response", {}).get("text") == prior["original_text"])
            if reusable:
                result = deepcopy(prior)
            else:
                persist("transcribing", None)
                upload_name = Path(original_filename.replace("\\", "/")).name if original_filename else path.name
                raw, metadata = transcribe_once(path, self.api_key, source_prompt, transport=self.transport,
                                               upload_filename=upload_name)
                source = raw["text"]
                if not source.strip() or len(source) > 500_000:
                    raise ValueError("Invalid source text.")
                result = {"provider": "openai", "model": MODEL, "translation_model": TRANSLATION_MODEL,
                          "original_text": source, "english_text": "", "segments": [],
                          "speaker_turns": [], "speaker_roles": [], "audio_seconds": duration,
                          "language_hint": None, "selected_language": language, "needs_review": True,
                          "input_audio_sha256": audio_hash,
                          "stages": {"transcription": "completed", "translation": "pending"},
                          "provider_outputs": {"transcription": {"raw_response": raw, "metadata": metadata,
                              "prompt": source_prompt, "prompt_sha256": text_hash(source_prompt)}}}
            # Persist source before the second paid request, including on restart/manual retry.
            stage = "translation"
            result["stages"]["translation"] = "pending"
            persist("translating", result)
            source = result["original_text"]
            if len(source) > 30_000:
                raise ProviderError("Source transcript was saved. English translation exceeds this milestone's 30,000-character limit.")
            cached = result["provider_outputs"].get("translation", {})
            translated = None
            if (cached.get("prompt_sha256") == text_hash(english_prompt)
                    and cached.get("source_sha256") == text_hash(source)
                    and cached.get("model") == TRANSLATION_MODEL):
                try:
                    translated = parse_translation(cached["raw_response"])
                except (ValueError, KeyError, IndexError, TypeError):
                    pass  # Explicit manual processing may repeat a failed translation, never the source.
            if translated is None:
                raw, metadata = translate_once(source, self.api_key, english_prompt, transport=self.transport)
                result["provider_outputs"]["translation"] = {
                    "raw_response": raw, "metadata": metadata, "model": TRANSLATION_MODEL,
                    "prompt": english_prompt, "prompt_sha256": text_hash(english_prompt),
                    "source_sha256": text_hash(source)}
                # Retain raw response even if refused/truncated/unreadable.
                persist("translating", result)
                translated = parse_translation(raw)
            if len(translated) > 500_000:
                raise ValueError("Invalid translated text.")
            result.update(english_text=translated,
                          stages={"transcription": "completed", "translation": "completed"})
            result["timings"] = {"processing_seconds_this_attempt": round(perf_counter() - started, 3)}
            persist("complete", result)
            return result
        except ProviderError:
            raise
        except httpx.RequestError:
            raise ProviderError(f"OpenAI {stage} connection failed or timed out. Processing may have been billed; no automatic retry was made.") from None
        except RuntimeError as exc:
            match = re.search(r"HTTP (\d{3})", str(exc))
            code = int(match.group(1)) if match else None
            hint = {401: "Check OPENAI_API_KEY in backend/.env and restart.",
                    403: "Check project access to the requested model.",
                    429: "Check project billing, quota and rate limits.",
                    400: "Check the recording format and request settings."}.get(code, "Inspect the failed stage before retrying.")
            raise ProviderError(f"OpenAI {stage} failed" + (f" (HTTP {code})" if code else "")
                                + f". {hint} No automatic retry was made.", code) from None
        except (ValueError, KeyError, IndexError, TypeError):
            raise ProviderError(f"OpenAI {stage} returned an empty, incomplete or invalid result. Saved source is retained; no automatic retry was made.") from None
