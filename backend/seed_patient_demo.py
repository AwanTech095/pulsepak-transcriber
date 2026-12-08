"""Operator command: seed the fictional demo patient and print ONE new linking code.

The code is shown only on this terminal and stored only as a hash. Do not paste it
into Git, chat logs or screenshots. There is deliberately no HTTP endpoint for this.

    python seed_patient_demo.py                 # seed + new 72-hour code
    python seed_patient_demo.py --hours 2       # shorter-lived code
    python seed_patient_demo.py --unlink        # also remove the account link (rehearsal reset)
"""

import argparse
from datetime import timedelta
from pathlib import Path

from main_app.patients import DEMO_PATIENT, Patients
from transcriber.store import Store

DEFAULT_DATA = Path(__file__).resolve().parents[1] / "data" / "main_app"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA,
                        help="Backend data folder (default: repository data/main_app).")
    parser.add_argument("--hours", type=float, default=72, help="Code lifetime in hours (default 72).")
    parser.add_argument("--unlink", action="store_true",
                        help="Remove any existing account link for the demo patient first.")
    args = parser.parse_args(argv)
    if args.hours <= 0:
        parser.error("--hours must be positive.")

    patients = Patients(Store(args.data_dir, recover=False))
    patients.upsert_patient(DEMO_PATIENT)
    if args.unlink and patients.unlink_patient(DEMO_PATIENT.id):
        print("Removed the existing account link for the demo patient.")
    code = patients.issue_code(DEMO_PATIENT.id, timedelta(hours=args.hours))
    print("Fictional demo patient is ready (no real patient data).")
    print(f"  Patient ID : {DEMO_PATIENT.id}")
    print(f"  Link code  : {code}   (single use, expires in {args.hours:g} h; shown only once)")


if __name__ == "__main__":
    main()
