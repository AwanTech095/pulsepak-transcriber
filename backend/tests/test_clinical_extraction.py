from copy import deepcopy
import json
from pathlib import Path

import httpx
import pytest

import check_clinical_extraction as check
from main_app.clinical_extraction import (
    MODEL, PROMPT_PATH, ExtractionError, attach_evidence, build_request, evidence_location,
    numbered_source, parse_response,
)

FIXTURES = Path(__file__).parent / "fixtures/clinical_extraction"


def fixture(name="history"):
    data = json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))
    wire = deepcopy(data["expected_draft"]["content"])
    for items in wire.values():
        for item in items:
            item["evidence"] = [{"quote": span["quote"]} for span in item["evidence"]]
    return data, wire


def completion(wire):
    return {"model": MODEL, "choices": [{"finish_reason": "stop", "message": {
        "content": json.dumps(wire), "refusal": None}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 200}}


@pytest.mark.parametrize("name", ["history", "plan"])
def test_single_structured_request_validates_and_saves_isolated_artifacts(tmp_path, name):
    data, wire = fixture(name)
    calls = []
    prompt = PROMPT_PATH.read_text(encoding="utf-8").strip()

    def handler(request):
        calls.append(request)
        assert str(request.url) == "https://api.openai.com/v1/chat/completions"
        body = json.loads(request.content)
        assert body["model"] == MODEL
        assert body["store"] is False
        assert body["messages"] == [{"role": "system", "content": prompt},
                                    {"role": "user", "content": json.dumps(numbered_source(data["source_text"]), ensure_ascii=False)}]
        spec = body["response_format"]["json_schema"]
        assert spec["strict"] is True
        evidence = spec["schema"]["$defs"]["Evidence"]
        assert set(evidence["required"]) == {"source_line"}
        assert set(evidence["properties"]) == set(evidence["required"])
        assert evidence["properties"]["source_line"]["enum"] == [
            line["line"] for line in numbered_source(data["source_text"])["transcript_lines"]]
        assert evidence["additionalProperties"] is False
        assert len(spec["schema"]["required"]) == 12
        assert "expected_draft" not in request.content.decode()
        return httpx.Response(200, json=completion(wire), headers={"x-request-id": "mock-request"})

    directory = tmp_path / "run"
    result = check.run_check(data["source_text"], directory, "fake-key", input_label="fixture",
                             prompt=prompt, transport=httpx.MockTransport(handler))
    assert len(calls) == 1
    assert result["status"] == "validated_needs_review"
    assert result["database_approval_verified"] is False
    assert result["semantic_accuracy_verified"] is False
    assert result["usage"]["completion_tokens"] == 200
    assert json.loads((directory / "extracted-content.json").read_text()) == data["expected_draft"]["content"]
    assert (directory / "review.html").exists()
    assert (directory / "raw-response.json").exists()
    assert (directory / "source-transcript.txt").read_bytes() == data["source_text"].encode()
    for path in directory.iterdir():
        assert "fake-key" not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("kind,code", [
    ("refusal", "refused"), ("truncated", "incomplete_response"),
    ("malformed", "invalid_json"), ("quote", "evidence_not_found"),
    ("schema", "schema_invalid"), ("http", "http_429"), ("redirect", "http_307"),
])
def test_failed_responses_are_saved_never_published_or_retried(tmp_path, kind, code):
    data, wire = fixture()
    raw = completion(wire)
    if kind == "refusal":
        raw["choices"][0]["message"]["refusal"] = "Mock refusal"
    elif kind == "truncated":
        raw["choices"][0]["finish_reason"] = "length"
    elif kind == "malformed":
        raw["choices"][0]["message"]["content"] = "{"
    elif kind == "quote":
        wire["medical_history"][0]["evidence"][0]["quote"] = "Not in source"
        raw = completion(wire)
    elif kind == "schema":
        wire["medical_history"][0]["assertion"] = "invented"
        raw = completion(wire)
    calls = []

    def handler(request):
        calls.append(request)
        if kind == "http":
            return httpx.Response(429, json={"error": {"message": "Echo fake-key"}})
        if kind == "redirect":
            return httpx.Response(307, json={"message": "redirect"},
                                  headers={"location": "https://other.invalid/"})
        return httpx.Response(200, json=raw)

    directory = tmp_path / "run"
    result = check.run_check(data["source_text"], directory, "fake-key", input_label="fixture",
                             prompt="fixture prompt", transport=httpx.MockTransport(handler))
    assert len(calls) == 1
    assert result["status"] == "failed" and result["failure_code"] == code
    assert (directory / "raw-response.json").exists()
    assert not (directory / "extracted-content.json").exists()
    assert not (directory / "review.html").exists()
    for path in directory.iterdir():
        assert "fake-key" not in path.read_text(encoding="utf-8")


def test_network_failure_is_not_retried_and_retains_input(tmp_path):
    data, _ = fixture()
    calls = []

    def handler(request):
        calls.append(request)
        raise httpx.ReadTimeout("secret diagnostic must not be logged", request=request)

    directory = tmp_path / "run"
    result = check.run_check(data["source_text"], directory, "fake-key", input_label="fixture",
                             prompt="fixture prompt", transport=httpx.MockTransport(handler))
    assert len(calls) == 1
    assert result["failure_code"] == "connection_or_timeout"
    assert (directory / "source-transcript.txt").exists()
    assert not (directory / "raw-response.txt").exists()
    assert "secret diagnostic" not in (directory / "metadata.json").read_text()


def test_repeated_quote_is_rejected_instead_of_attached_to_first_occurrence():
    _, wire = fixture()
    quote = wire["medical_history"][0]["evidence"][0]["quote"]
    source = " ".join(span["quote"] for items in wire.values() for item in items for span in item["evidence"])
    with pytest.raises(ExtractionError, match="ambiguous_evidence"):
        attach_evidence(wire, source + " " + quote)


def test_unique_unicode_quote_gets_local_code_point_offsets():
    _, wire = fixture()
    source = "\U0001f642\n" + "\n".join(span["quote"] for items in wire.values() for item in items for span in item["evidence"])
    content = attach_evidence(wire, source)
    assert content.patient_information[0].evidence[0].start == 2
    content.validate_evidence(source)


def test_line_locator_disambiguates_repeated_answers_and_preserves_unicode_offsets():
    source = "\U0001f642 First question?\r\nYes.\r\nSecond question?\r\nYes."
    span = evidence_location({"quote": "Yes.", "source_line_start": 4, "source_line_end": 4}, source)
    assert span == {"quote": "Yes.", "start": source.rindex("Yes."), "end": len(source)}


def test_source_line_copies_original_text_and_selected_repeated_occurrence():
    source = "\U0001f642 First question?\r\n  Yes. \r\nSecond question?\r\n  Yes. \r\n"
    span = evidence_location({"source_line": 4}, source)
    assert span == {"quote": "Yes.", "start": source.rindex("Yes."), "end": source.rindex("Yes.") + 4}
    assert source[span["start"]:span["end"]] == span["quote"]


@pytest.mark.parametrize("number", [0, -1, 4, True, "1", None, 2])
def test_source_line_rejects_invalid_or_blank_lines(number):
    with pytest.raises(ExtractionError, match="invalid_evidence_lines"):
        evidence_location({"source_line": number}, "First.\n\nLast.")


def test_request_only_allows_existing_nonblank_line_ids():
    source = "\U0001f642 First.\r\n\r\nLong final line. More than one sentence."
    request = build_request(source, "Use source lines.")
    schema = request["response_format"]["json_schema"]["schema"]["$defs"]["Evidence"]
    assert schema["properties"]["source_line"]["enum"] == [1, 3]
    assert json.loads(request["messages"][1]["content"])["transcript_lines"] == [
        {"line": 1, "text": "\U0001f642 First.\r\n"},
        {"line": 3, "text": "Long final line. More than one sentence."},
    ]
    assert evidence_location({"source_line": 3}, source)["quote"] == "Long final line. More than one sentence."


def test_whitespace_joined_question_answer_restores_exact_saved_quote():
    source = "Earlier.\nAny pain?\r\n\r\nNo pain.\nLater."
    span = evidence_location({"quote": "Any pain? No pain.", "source_line_start": 2, "source_line_end": 4}, source)
    assert span["quote"] == "Any pain?\r\n\r\nNo pain."
    assert source[span["start"]:span["end"]] == span["quote"]


@pytest.mark.parametrize("first,last", [(0, 1), (2, 1), (1, 9), (True, 1), (1, None)])
def test_invalid_line_locators_are_rejected(first, last):
    with pytest.raises(ExtractionError, match="invalid_evidence_lines"):
        evidence_location({"quote": "Yes.", "source_line_start": first, "source_line_end": last}, "Yes.")


def test_line_locator_never_falls_back_to_a_different_source_line():
    with pytest.raises(ExtractionError, match="evidence_not_found"):
        evidence_location({"quote": "No pain.", "source_line_start": 1, "source_line_end": 1}, "Pain present.\nNo pain.")


def test_repetition_in_selected_range_is_still_rejected():
    with pytest.raises(ExtractionError, match="ambiguous_evidence"):
        evidence_location({"quote": "Yes.", "source_line_start": 1, "source_line_end": 2}, "Yes.\nYes.")


@pytest.mark.parametrize("quote", ["No fever.", "no pain.", "No pain!", "No 5 mg."])
def test_evidence_matching_does_not_repair_words_punctuation_case_or_numbers(quote):
    with pytest.raises(ExtractionError, match="evidence_not_found"):
        evidence_location({"quote": quote, "source_line_start": 1, "source_line_end": 1}, "No pain. No 50 mg.")


@pytest.mark.parametrize("kind", ["medication", "measurement"])
def test_null_details_need_explicit_missing_flags(kind):
    data, wire = fixture()
    if kind == "medication":
        wire["medications"][0]["missing_details"].remove("dose")
    else:
        wire["measurements"][0]["unit"] = None
    with pytest.raises(ExtractionError, match="missing_detail_flags"):
        attach_evidence(wire, data["source_text"])


@pytest.mark.parametrize("text", ["", "   ", "x" * 30001])
def test_invalid_input_cannot_build_a_paid_request(text):
    with pytest.raises(ExtractionError, match="invalid_source"):
        build_request(text, "prompt")


@pytest.mark.parametrize("body", [b"not json", b"[]", b'{}', b'{"choices": [null]}'])
def test_malformed_outer_response_is_rejected(body):
    with pytest.raises(ExtractionError):
        parse_response(httpx.Response(200, content=body), "source")


def test_duplicate_keys_are_rejected_instead_of_silently_overwritten():
    data, wire = fixture()
    raw = completion(wire)
    raw["choices"][0]["message"]["content"] = '{"allergies": [], "allergies": []}'
    with pytest.raises(ExtractionError, match="duplicate_json_key"):
        parse_response(httpx.Response(200, json=raw), data["source_text"])


def test_dry_run_reads_neither_key_nor_network_and_creates_no_outputs(tmp_path, monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("Dry run must not read credentials or send requests")

    monkeypatch.setattr(check, "load_openai_key", forbidden)
    monkeypatch.setattr(check, "request_once", forbidden)
    output = tmp_path / "outputs"
    assert check.main(["--fixture", "history", "--dry-run", "--output-dir", str(output)]) == 0
    assert not output.exists()
    assert "No API key read" in capsys.readouterr().out


def test_utf8_file_dry_run_preserves_crlf_in_source_hash(tmp_path, monkeypatch, capsys):
    source = tmp_path / "english.txt"
    source.write_bytes(b"First line.\r\nSecond line.\r\n")
    monkeypatch.setattr(check, "load_openai_key", lambda: pytest.fail("Key read during dry run"))
    assert check.main(["--transcript", str(source), "--dry-run"]) == 0
    assert check.text_hash(source.read_bytes().decode()) in capsys.readouterr().out


def test_html_review_escapes_source_and_model_text():
    data, wire = fixture()
    content = attach_evidence(wire, data["source_text"])
    content.patient_information[0].value = "<script>alert(1)</script>"
    result = check.review_html("<img src=x onerror=alert(1)>", content)
    assert "<script>" not in result and "<img " not in result
    assert "&lt;script&gt;" in result and "&lt;img " in result
