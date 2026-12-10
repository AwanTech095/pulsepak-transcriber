"""Serve only authenticated patient routes to a phone on the same local network.

Use the PC's Wi-Fi IPv4 address for --host. The doctor/transcriber API remains
bound to loopback in run_main_app.py and is not exposed by this demo launcher.
"""

import argparse
from pathlib import Path

import uvicorn
from fastapi import FastAPI

from main_app.auth import verifier_from_settings
from main_app.patient_routes import patient_router
from main_app.patients import Patients
from transcriber.store import Store


def create_patient_demo_app(data_dir: Path | None = None) -> FastAPI:
    root = data_dir or Path(__file__).resolve().parents[1] / "data" / "main_app"
    app = FastAPI(title="PulsePak patient demo")
    app.include_router(patient_router(Patients(Store(root, recover=False)), verifier_from_settings()))
    @app.get("/health")
    def health():
        return {"status": "ready"}
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", required=True, help="PC Wi-Fi IPv4 address, e.g. 192.168.1.2")
    parser.add_argument("--port", type=int, default=8015)
    args = parser.parse_args()
    uvicorn.run(create_patient_demo_app(), host=args.host, port=args.port)


if __name__ == "__main__":
    main()
