"""Clinical draft v1 contract only; no provider calls or database side effects."""

import hashlib
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=False)


Assertion = Literal["present", "denied", "uncertain", "not_applicable"]


class Evidence(Contract):
    quote: str = Field(min_length=1)
    start: int = Field(ge=0)
    end: int = Field(gt=0)

    @model_validator(mode="after")
    def ordered(self):
        if self.end <= self.start:
            raise ValueError("Evidence end must be after start.")
        return self


class SupportedItem(Contract):
    assertion: Assertion
    context: str | None = Field(description="Only context explicitly supported by the quote.")
    evidence: list[Evidence] = Field(min_length=1)
    missing_details: list[str]


class Fact(SupportedItem):
    field: str = Field(min_length=1, description="Descriptive field, e.g. age or symptom_duration.")
    value: str = Field(min_length=1)


class Medication(SupportedItem):
    name: str | None
    description: str = Field(min_length=1)
    dose: str | None
    unit: str | None
    route: str | None
    frequency: str | None
    duration: str | None
    use: Literal["reported_history", "explicit_plan", "uncertain"]


class Measurement(SupportedItem):
    name: str = Field(min_length=1)
    value: str = Field(min_length=1, description="Preserve stated precision/ranges; no conversions.")
    unit: str | None
    source: Literal["patient_report", "chart_mentioned", "clinician_stated", "uncertain"]


class ClinicalContent(Contract):
    patient_information: list[Fact]
    presenting_complaints: list[Fact]
    symptom_details: list[Fact]
    medical_history: list[Fact]
    surgical_procedure_history: list[Fact]
    medications: list[Medication]
    allergies: list[Fact]
    measurements: list[Measurement]
    examination_findings: list[Fact]
    stated_assessments: list[Fact]
    investigations: list[Fact]
    instructions_follow_up: list[Fact]

    def validate_evidence(self, source_text: str) -> None:
        """Offsets are Python Unicode code points, end-exclusive, in exact saved text.

        Checks literal grounding only, not meaning, speaker identity or clinical truth.
        """
        for group in type(self).model_fields:
            for item in getattr(self, group):
                for span in item.evidence:
                    if not span.quote.strip() or span.end > len(source_text) or source_text[span.start:span.end] != span.quote:
                        raise ValueError(f"Evidence does not match approved text in {group}.")


class DraftProvenance(Contract):
    """Assigned/verified by the backend later, never trusted from model output."""

    job_id: str = Field(min_length=1)
    transcript_revision: int = Field(ge=1)
    input_kind: Literal["approved_english_translation"]
    input_sha256: str = Field(pattern=r"^[a-f0-9]{64}$")
    extractor: str = Field(min_length=1)
    prompt_version: str = Field(min_length=1)


class ClinicalDraft(Contract):
    schema_version: Literal["1.0"]
    status: Literal["draft"]
    provenance: DraftProvenance
    content: ClinicalContent

    def validate_source(self, source_text: str) -> None:
        digest = hashlib.sha256(source_text.encode("utf-8")).hexdigest()
        if digest != self.provenance.input_sha256:
            raise ValueError("Input text hash does not match provenance.")
        self.content.validate_evidence(source_text)
