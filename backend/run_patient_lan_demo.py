"""Serve only authenticated patient routes to a phone on the same local network.

Use the PC's Wi-Fi IPv4 address for --host. The doctor/transcriber API remains
bound to loopback in run_main_app.py and is not exposed by this demo launcher.
"""

import argparse
import socket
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


def active_ipv4() -> str:
    """Select the IPv4 address used for the PC's current default route."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
        connection.connect(("1.1.1.1", 80))  # UDP connect selects a route; sends no packet.
        address = connection.getsockname()[0]
    if address.startswith("127."):
        raise RuntimeError("Connect the PC to the phone's hotspot or a shared Wi-Fi network first.")
    return address


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--host", help="PC Wi-Fi IPv4 address; defaults to the active network address")
    parser.add_argument("--port", type=int, default=8015)
    args = parser.parse_args()
    host = args.host or active_ipv4()
    print(f"On the phone, set Demo connection to http://{host}:{args.port}", flush=True)
    uvicorn.run(create_patient_demo_app(), host=host, port=args.port)


if __name__ == "__main__":
    main()
