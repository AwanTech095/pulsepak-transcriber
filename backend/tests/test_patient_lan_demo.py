"""The Wi-Fi demo exposes patient access only, never the doctor API."""

from fastapi.testclient import TestClient

from run_patient_lan_demo import create_patient_demo_app


def test_lan_demo_only_exposes_patient_routes(tmp_path, monkeypatch):
    monkeypatch.setenv("PULSEPAK_FIREBASE_PROJECT_ID", "pulsepak-development")
    app = create_patient_demo_app(tmp_path)
    with TestClient(app) as client:
        assert client.get("/health").json() == {"status": "ready"}
        assert client.get("/api/me/patient-record").status_code == 401
        assert client.post("/api/me/link", json={"patient_id": "x", "link_code": "y"}).status_code == 401
        assert client.get("/api/jobs").status_code == 404
