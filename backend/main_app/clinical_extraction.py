"""Standalone structured extraction helpers; no app routes, approval or persistence."""

from copy import deepcopy
import hashlib
import json
from pathlib import Path
import re
from time import perf_counter

import httpx

from .clinical_schema import ClinicalContent

MODEL = "gpt-4.1-mini"
PROMPT_VERSION = "clinical-extraction-v4-derived-missing-details"
PROMPT_PATH = Path(__file__).resolve().parents[1] / "prompts/clinical_extraction_v1.txt"
MAX_SOURCE_CHARACTERS = 30_000


class ExtractionError(ValueError):
    """Stable local failure codes; no provider/transcript text in error messages."""


def text_hash(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def wire_schema(source):
    """Constrain evidence to existing lines; local code copies their exact text."""
    schema = ClinicalContent.model_json_schema()
    evidence = schema["$defs"]["Evidence"]
    evidence["properties"] = {
        "source_line": {
            "type": "integer",
            "enum": [line["line"] for line in numbered_source(source)["transcript_lines"]],
            "description": "Existing source line supporting the fact. Include question lines when needed for context.",
        },
    }
    evidence["required"] = list(evidence["properties"])
    return schema


def numbered_source(source):
    return {"transcript_lines": [
        {"line": index, "text": text}
        for index, text in enumerate(source.splitlines(keepends=True), start=1)
        if text.strip()
    ]}


def build_request(source, prompt):
    if not isinstance(source, str) or not source.strip() or len(source) > MAX_SOURCE_CHARACTERS:
        raise ExtractionError("invalid_source")
    if not isinstance(prompt, str) or not prompt.strip():
        raise ExtractionError("invalid_prompt")
    return {
        "model": MODEL, "temperature": 0, "max_completion_tokens": 12000, "store": False,
        "messages": [{"role": "system", "content": prompt},
                     {"role": "user", "content": json.dumps(numbered_source(source), ensure_ascii=False)}],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "clinical_content_v1", "strict": True, "schema": wire_schema(source)}},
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


def evidence_location(span, source):
    keys = set(span)
    if keys == {"source_line"}:
        number = span["source_line"]
        lines = source.splitlines(keepends=True)
        if type(number) is not int or not 1 <= number <= len(lines):
            raise ExtractionError("invalid_evidence_lines")
        line = lines[number - 1]
        quote = line.strip()
        if not quote:
            raise ExtractionError("invalid_evidence_lines")
        start = sum(len(text) for text in lines[:number - 1]) + len(line) - len(line.lstrip())
        return {"quote": quote, "start": start, "end": start + len(quote)}
    if keys not in ({"quote"}, {"quote", "source_line_start", "source_line_end"}):
        raise ExtractionError("invalid_evidence")
    quote = span["quote"]
    if not isinstance(quote, str) or not quote.strip():
        raise ExtractionError("invalid_evidence")
    offset, window = 0, source
    if "source_line_start" in span:
        first, last = span["source_line_start"], span["source_line_end"]
        lines = source.splitlines(keepends=True)
        if (type(first) is not int or type(last) is not int
                or not 1 <= first <= last <= len(lines)):
            raise ExtractionError("invalid_evidence_lines")
        offset = sum(len(line) for line in lines[:first - 1])
        window = "".join(lines[first - 1:last])
    start = window.find(quote)
    if start >= 0:
        end = start + len(quote)
        if window.find(quote, start + 1) >= 0:
            raise ExtractionError("ambiguous_evidence")
    else:
        # Restore source whitespace only. Words, punctuation and case remain exact.
        pattern = re.compile(r"\s+".join(re.escape(word) for word in quote.split()))
        match = pattern.search(window)
        if match is None:
            raise ExtractionError("evidence_not_found")
        if pattern.search(window, match.start() + 1) is not None:
            raise ExtractionError("ambiguous_evidence")
        start, end = match.span()
    start, end = offset + start, offset + end
    return {"quote": source[start:end], "start": start, "end": end}


def attach_evidence(payload, source, *, derived_details=None):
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
                if not isinstance(span, dict):
                    raise ExtractionError("invalid_evidence")
                located = evidence_location(span, source)
                span.clear()
                span.update(located)
    validated = ClinicalContent.model_validate(content)
    validated.validate_evidence(source)
    additions = derive_missing_detail_flags(validated)
    if derived_details is not None:
        derived_details.extend(additions)
    validate_details(validated)
    return validated


def derive_missing_detail_flags(validated):
    """Label existing nulls mechanically; never fill a clinical field or infer facts."""
    additions = []
    for group, fields in (
        ('medications', ('name', 'dose', 'unit', 'route', 'frequency', 'duration')),
        ('measurements', ('unit',)),
    ):
        for index, item in enumerate(getattr(validated, group)):
            missing = [field for field in fields
                       if getattr(item, field) is None and field not in item.missing_details]
            if missing:
                item.missing_details.extend(missing)
                additions.append({'group': group, 'item_index': index, 'fields': missing})
    return additions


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


def parse_response(response, source, *, derived_details=None):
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
    return attach_evidence(load_json(text), source, derived_details=derived_details), raw
