from copy import deepcopy
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from main_app.clinical_schema import ClinicalContent, ClinicalDraft


FIXTURES = Path(__file__).parent / "fixtures" / "clinical_extraction"


def sample(name="history"):
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("name", ["history", "plan"])
def test_contract_and_grounding_for_synthetic_examples(name):
    fixture = sample(name)
    draft = ClinicalDraft.model_validate(fixture["expected_draft"])
    draft.validate_source(fixture["source_text"])
    assert json.loads(draft.model_dump_json()) == fixture["expected_draft"]


def test_denial_missing_medicine_and_unperformed_exam_remain_distinct():
    draft = ClinicalDraft.model_validate(sample()["expected_draft"])
    assert draft.content.medical_history[0].assertion == "denied"
    medicine = draft.content.medications[0]
    assert medicine.name is None and medicine.dose is None
    assert "dose" in medicine.missing_details
    assert draft.content.allergies == []
    assert draft.content.examination_findings == []
    assert draft.content.measurements[0].source == "chart_mentioned"


@pytest.mark.parametrize("change", ["quote", "negative_offset", "reversed", "outside", "no_evidence"])
def test_unusable_evidence_is_rejected(change):
    fixture = sample()
    content = deepcopy(fixture["expected_draft"]["content"])
    item = content["medical_history"][0]
    if change == "quote":
        item["evidence"][0]["quote"] = "Unsupported statement"
    elif change == "negative_offset":
        item["evidence"][0]["start"] = -1
    elif change == "reversed":
        item["evidence"][0]["end"] = item["evidence"][0]["start"]
    elif change == "outside":
        item["evidence"][0]["end"] = len(fixture["source_text"]) + 10
    else:
        item["evidence"] = []
    with pytest.raises(ValueError):
        ClinicalContent.model_validate(content).validate_evidence(fixture["source_text"])


def test_changed_input_is_rejected_even_when_quotes_still_match():
    fixture = sample()
    draft = ClinicalDraft.model_validate(fixture["expected_draft"])
    with pytest.raises(ValueError, match="hash"):
        draft.validate_source(fixture["source_text"] + "\nNew saved text.")


def test_unicode_offsets_use_code_points_and_preserve_exact_whitespace():
    content = {key: [] for key in ClinicalContent.model_fields}
    text = "\U0001f642  No fever.\n"
    content["symptom_details"] = [{
        "field": "fever", "value": "Fever", "assertion": "denied",
        "context": None, "missing_details": [],
        "evidence": [{"quote": "No fever.", "start": 3, "end": 12}],
    }]
    validated = ClinicalContent.model_validate(content)
    validated.validate_evidence(text)
    with pytest.raises(ValueError, match="Evidence"):
        validated.validate_evidence(text.replace("  ", " "))


@pytest.mark.parametrize("change", ["extra", "missing_group", "bad_assertion", "revision_type", "approved"])
def test_invalid_contract_is_rejected(change):
    payload = sample()["expected_draft"]
    if change == "extra":
        payload["invented_diagnosis"] = "unsupported"
    elif change == "missing_group":
        del payload["content"]["allergies"]
    elif change == "bad_assertion":
        payload["content"]["medical_history"][0]["assertion"] = "absent"
    elif change == "revision_type":
        payload["provenance"]["transcript_revision"] = "1"
    else:
        payload["status"] = "approved"
    with pytest.raises(ValidationError):
        ClinicalDraft.model_validate(payload)


def test_published_json_schema_matches_python_contract():
    published = json.loads((FIXTURES / "clinical-draft.schema.json").read_text(encoding="utf-8"))
    assert published == ClinicalDraft.model_json_schema()


def test_whitespace_only_quote_is_not_clinical_evidence():
    payload = sample()['expected_draft']['content']
    payload['medical_history'][0]['evidence'] = [{'quote': ' ', 'start': 0, 'end': 1}]
    with pytest.raises(ValueError, match='Evidence'):
        ClinicalContent.model_validate(payload).validate_evidence(' ')
