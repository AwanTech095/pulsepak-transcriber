"""Issue a one-time patient linking code in the operator's terminal only.

Run from repository root:
  python backend/issue_patient_code.py --patient-id demo-consultation-<job-id>
Do not copy the code into Git, chat or screenshots. Codes expire after 72 hours.
"""

import argparse
from datetime import timedelta
from pathlib import Path

from main_app.patients import Patients
from transcriber.store import Store

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "main_app"


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--patient-id", required=True)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA)
    args = parser.parse_args()
    code = Patients(Store(args.data_dir, recover=False)).issue_code(args.patient_id)
    print(f"Patient ID: {args.patient_id}")
    print(f"One-time linking code: {code} (expires in 72 hours)")


if __name__ == "__main__":
    main()
