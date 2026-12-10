"""Publish selected, approved prototype evidence as a fictional patient-app demo.

This operator command reads the source prototype database and writes only a
small patient-facing record to the mobile backend database. It does not copy
the recording, transcript, raw model response or whole clinical draft.

Example (from repository root):
  python backend/publish_demo_patient.py --source-db ../pulsepak-transcriber/data/main_app/jobs.sqlite3 \
    --job-id 5ac7eaa3-5b4b-474e-82b9-6e976c4d961a
"""

import argparse
import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

from main_app.clinical_schema import ClinicalDraft
from main_app.patients import Observation, PatientRecord, Patients, Visit
from transcriber.store import Store

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "main_app"


def publish(source_db: Path, data_dir: Path, job_id: str, patient_id: str,
            clinician: str | None = None) -> PatientRecord:
    if not re.fullmatch(r"PP-DEMO-[0-9]{3,5}", patient_id):
        raise ValueError("Use a short demo patient ID such as PP-DEMO-003.")
    source_db = source_db.resolve(strict=True)
    with sqlite3.connect(f"file:{source_db.as_posix()}?mode=ro", uri=True) as source:
        job_row = source.execute("SELECT payload FROM jobs WHERE id=?", (job_id,)).fetchone()
        if job_row is None:
            raise ValueError("Consultation job was not found in the source database.")
        job = json.loads(job_row[0])
        if job.get("status") != "approved" or job.get("approved_revision") != job.get("current_revision"):
            raise ValueError("The selected transcript is not currently approved.")
        review_row = source.execute(
            "SELECT run_id,payload FROM clinical_reviews WHERE job_id=?", (job_id,)
        ).fetchone()
        if review_row is None:
            raise ValueError("The selected job has no approved clinical draft.")
        run_id, review_payload = review_row
        review = json.loads(review_payload)
        revision = review.get("approved_revision")
        if not revision or revision != review.get("current_revision"):
            raise ValueError("The clinical draft is not approved at its current revision.")
        run_row = source.execute(
            "SELECT payload FROM clinical_extraction_runs WHERE run_id=? AND job_id=?", (run_id, job_id)
        ).fetchone()
        draft_row = source.execute(
            "SELECT payload FROM clinical_draft_revisions WHERE run_id=? AND job_id=? AND revision=?",
            (run_id, job_id, revision),
        ).fetchone()
        if run_row is None or draft_row is None:
            raise ValueError("The approved run or clinical revision is missing.")
        run = json.loads(run_row[0])
        if run.get("status") != "completed":
            raise ValueError("The selected clinical run did not complete.")
        snapshot = run.get("input_snapshot") or {}
        english = snapshot.get("english_text")
        if (snapshot.get("revision") != job.get("approved_revision")
                or english != job.get("corrected_english")):
            raise ValueError("The clinical input no longer matches the approved transcript.")
        draft = ClinicalDraft.model_validate(json.loads(draft_row[0]))
        if draft.provenance.job_id != job_id or draft.provenance.transcript_revision != snapshot["revision"]:
            raise ValueError("Clinical provenance does not match the selected job.")
        draft.validate_source(english)

    info = [item for item in draft.content.patient_information
            if item.field == "patient_name" and item.assertion == "present"]
    if len(info) != 1:
        raise ValueError("An unambiguous patient name is required for this demo.")
    complaints = [item.value for item in draft.content.presenting_complaints
                  if item.assertion == "present"]
    details = [item for item in draft.content.symptom_details
               if item.assertion == "present" and item.field in
               {"daytime_urinary_frequency", "nocturia_frequency"}]
    summary_parts = complaints + [f"{item.field.replace('_', ' ')}: {item.value}" for item in details]
    if not summary_parts:
        raise ValueError("The approved draft has no presenting complaint to display.")
    measurements = [Observation(name=item.name, value=item.value, unit=item.unit)
                    for item in draft.content.measurements if item.assertion == "present"]
    # A historical medication mention is not a prescription. This view only
    # publishes recorded complaint facts; medicines/follow-up remain empty.
    record = PatientRecord(
        id=patient_id,
        name=info[0].value,
        registration=patient_id,
        latestVisit=Visit(
            id=f"demo-visit-{job_id}",
            date=datetime.fromisoformat(job["created_at"]).date().isoformat(),
            clinician=clinician,
            summary="Reported: " + ". ".join(summary_parts).rstrip(".") + ".",
            observations=measurements,
        ),
        medicines=[],
        nextFollowUp=None,
        demo=True,
    )
    Patients(Store(data_dir, recover=False)).upsert_patient(record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--source-db", type=Path, required=True)
    parser.add_argument("--job-id", required=True)
    parser.add_argument("--patient-id", required=True,
                        help="Short demo ID assigned by the operator, e.g. PP-DEMO-003.")
    parser.add_argument("--clinician", help="Clinician name verified and supplied by the operator.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    record = publish(args.source_db, args.data_dir, args.job_id, args.patient_id, args.clinician)
    print(f"Published fictional demo patient: {record.name}")
    print(f"Patient ID: {record.id}")
    print("Issue a one-time linking code separately; no account was linked.")


if __name__ == "__main__":
    main()
