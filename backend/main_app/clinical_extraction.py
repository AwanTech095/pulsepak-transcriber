"""Standalone structured extraction helpers; no app routes, approval or persistence."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
from time import perf_counter

import httpx

from .clinical_schema import ClinicalContent

MODEL = "gpt-4.1-mini"
PROMPT_VERSION = "clinical-extraction-v1"
PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts/clinical_extraction_v1.txt"
MAX_SOURCE_CHARACTERS = 30_000


class ExtractionError(ValueError):
    """Stable local failure codes; no provider/transcript text in error messages."""


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def wire_schema():
    """Quote-only evidence on the wire; offsets are assigned deterministically.

    Preserve the accepted storage contract without asking a model to count Unicode
    characters. Repeated quotes must be expanded, never attached to an arbitrary turn.
    """
    schema = ClinicalContent.model_json_schema()
    evidence = schema["$defs"]["Evidence"]
    evidence["properties"] = {"quote": evidence["properties"]["quote"]}
    evidence["required"] = ["quote"]
    return schema


def build_request(source, prompt):
    if not isinstance(source, str) or not source.strip() or len(source) > MAX_SOURCE_CHARACTERS:
        raise ExtractionError("invalid_source")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ExtractionError("invalid_prompt")
    return {
        "model": MODEL, "temperature": 0, "max_completion_tokens": 12000, "store": False,
        "messages": [{"role": "system", "content": prompt},
                     {"role": "user", "content": source}],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "clinical_content_v1", "strict": True, "schema": wire_schema()}},
    }


def request_once(payload, api_key, *, transport=None, timeout=180):
    if not api_key:
        raise ExtractionError("missing_api_key")
    started = perf_counter()
    # HTTPX does not retry by default. No redirect or automatic second paid attempt.
    with httpx.Client(timeout=httpx.Timeout(timeout, connect=min(30, timeout)),
                      transport=transport, follow_redirects=False) as client:
        response = client.post("https://api.openai.com/v1/chat/completions",
                               headers={"Authorization": f"Bearer {api_key}"}, json=payload)
    return response, {"request_seconds": round(perf_counter() - started, 3),
                      "http_status": response.status_code,
                      "request_id": response.headers.get("x-request-id")}


def _unique_keys(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ExtractionError("duplicate_json_key")
        result[key] = value
    return result


def load_json(text):
    def reject_constant(_):
        raise ExtractionError("invalid_json_constant")

    try:
        return json.loads(text, object_pairs_hook=_unique_keys,
                          parse_constant=reject_constant)
    except (json.JSONDecodeError, UnicodeError):
        raise ExtractionError("invalid_json") from None


def attach_evidence(payload, source):
    content = deepcopy(payload)
    if not isinstance(content, dict):
        raise ExtractionError("invalid_content")
    for group in ClinicalContent.model_fields:
        items = content.get(group)
        if not isinstance(items, list):
            raise ExtractionError("invalid_group")
        for item in items:
            if not isinstance(item, dict) or not isinstance(item.get("evidence"), list):
                raise ExtractionError("invalid_evidence")
            for span in item["evidence"]:
                if not isinstance(span, dict) or set(span) != {"quote"}:
                    raise ExtractionError("invalid_evidence")
                quote = span["quote"]
                if not isinstance(quote, str) or not quote.strip():
                    raise ExtractionError("invalid_evidence")
                start = source.find(quote)
                if start == -1:
                    raise ExtractionError("evidence_not_found")
                if source.find(quote, start + 1) != -1:
                    raise ExtractionError("ambiguous_evidence")
                span.update(start=start, end=start + len(quote))
    validated = ClinicalContent.model_validate(content)
    validated.validate_evidence(source)
    validate_details(validated)
    return validated


def validate_details(validated):
    # Check mechanical null/flag consistency; this does not assess clinical meaning.
    for group in type(validated).model_fields:
        for item in getattr(validated, group):
            required = ('description',) if group == 'medications' else ('name', 'value') if group == 'measurements' else ('field', 'value')
            if any(not getattr(item, field).strip() for field in required):
                raise ExtractionError('empty_clinical_detail')
    for item in validated.medications:
        for field in ("name", "dose", "unit", "route", "frequency", "duration"):
            value = getattr(item, field)
            if value is None and field not in item.missing_details:
                raise ExtractionError("missing_detail_flags")
            if isinstance(value, str) and not value.strip():
                raise ExtractionError("empty_medication_detail")
    for item in validated.measurements:
        if item.unit is None and "unit" not in item.missing_details:
            raise ExtractionError("missing_detail_flags")


def parse_response(response, source):
    if response.status_code != 200:
        raise ExtractionError(f"http_{response.status_code}")
    raw = load_json(response.content)
    if not isinstance(raw, dict) or not isinstance(raw.get("choices"), list) or len(raw["choices"]) != 1:
        raise ExtractionError("invalid_response")
    choice = raw["choices"][0]
    if not isinstance(choice, dict) or not isinstance(choice.get("message"), dict):
        raise ExtractionError("invalid_response")
    if choice["message"].get("refusal"):
        raise ExtractionError("refused")
    if choice.get("finish_reason") != "stop":
        raise ExtractionError("incomplete_response")
    text = choice["message"].get("content")
    if not isinstance(text, str) or not text.strip():
        raise ExtractionError("empty_content")
    return attach_evidence(load_json(text), source), raw
