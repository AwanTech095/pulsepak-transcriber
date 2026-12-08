"""Patient API through the real app factory: synthetic Firebase ID tokens, mock certificate endpoint, fictional data."""

import threading
from datetime import timedelta
import time

import pytest
from fastapi.testclient import TestClient

from main_app.app import create_app
from main_app.auth import FirebaseKeySource, TokenVerifier
from main_app.patients import DEMO_PATIENT, MAX_FAILED_ATTEMPTS, Patients
from test_patient_auth import KEY_CERT, OTHER_KEY, PROJECT_ID, FakeGoogleCerts, token
from transcriber.store import Store

UNLINKED = {"status": "unlinked", "patient": None}
EXPECTED_PATIENT = {
    "id": "demo-patient-001", "name": "Ayesha Bibi", "registration": "PP-000482",
    "latestVisit": {"id": "demo-visit-001", "date": "2026-06-20", "clinician": "Dr. Sana Malik",
                    "summary": "Fatigue and body aches.",
                    "observations": [{"name": "Blood pressure", "value": "132/86", "unit": "mmHg"},
                                     {"name": "Blood glucose", "value": "182", "unit": "mg/dL"}]},
    "medicines": [], "nextFollowUp": None, "demo": True}


def auth(sub="account-a", **claims):
    return {"Authorization": f"Bearer {token(sub=sub, **claims)}"}


@pytest.fixture
def seeded(tmp_path):
    patients = Patients(Store(tmp_path, recover=False))
    patients.upsert_patient(DEMO_PATIENT)
    return patients


@pytest.fixture
def client(tmp_path, seeded):
    google = FakeGoogleCerts({"k1": KEY_CERT})
    verifier = TokenVerifier(PROJECT_ID, FirebaseKeySource(google.transport))
    with TestClient(create_app(tmp_path, token_verifier=verifier)) as test_client:
        yield test_client


def link(client, code, sub="account-a", patient_id=DEMO_PATIENT.id):
    return client.post("/api/me/link", headers=auth(sub),
                       json={"patient_id": patient_id, "link_code": code})


@pytest.mark.parametrize("headers", [
    pytest.param({}, id="no-token"),
    pytest.param({"Authorization": f"Bearer {token(key=OTHER_KEY)}"}, id="invalid-signature"),
    pytest.param(auth(exp=int(time.time()) - 120, iat=int(time.time()) - 600), id="expired"),
    pytest.param(auth(iss="https://securetoken.google.com/other-project"), id="wrong-issuer"),
    pytest.param(auth(aud="other-project"), id="wrong-audience"),
])
def test_both_routes_reject_bad_authentication(client, seeded, headers):
    code = seeded.issue_code(DEMO_PATIENT.id)
    read = client.get("/api/me/patient-record", headers=headers)
    claim = client.post("/api/me/link", headers=headers, json={"patient_id": DEMO_PATIENT.id, "link_code": code})
    for response in (read, claim):
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"
        assert "Ayesha" not in response.text
    # The rejected claim did not consume the code.
    assert link(client, code).status_code == 200


def test_new_account_is_unlinked_then_links_and_reads_its_record(client, seeded):
    response = client.get("/api/me/patient-record", headers=auth())
    assert response.status_code == 200 and response.json() == UNLINKED
    assert response.headers["Cache-Control"] == "no-store"

    linked = link(client, seeded.issue_code(DEMO_PATIENT.id))
    assert linked.status_code == 200
    assert linked.json() == {"status": "linked", "patient": EXPECTED_PATIENT}
    again = client.get("/api/me/patient-record", headers=auth())
    assert again.json() == {"status": "linked", "patient": EXPECTED_PATIENT}


def test_other_account_cannot_read_or_claim(client, seeded):
    assert link(client, seeded.issue_code(DEMO_PATIENT.id)).status_code == 200
    assert client.get("/api/me/patient-record", headers=auth("account-b")).json() == UNLINKED
    response = link(client, seeded.issue_code(DEMO_PATIENT.id), sub="account-b")
    assert response.status_code == 409 and response.json()["error"] == "patient_already_linked"
    assert "Ayesha" not in response.text
    assert client.get("/api/me/patient-record", headers=auth("account-b")).json() == UNLINKED


def test_read_route_ignores_any_patient_id_from_the_caller(client, seeded):
    assert link(client, seeded.issue_code(DEMO_PATIENT.id)).status_code == 200
    response = client.get("/api/me/patient-record", params={"patient_id": DEMO_PATIENT.id},
                          headers=auth("account-b"))
    assert response.json() == UNLINKED


@pytest.mark.parametrize("make_code,patient_id,status,error", [
    (lambda s: "AAAA-AAAA", DEMO_PATIENT.id, 403, "invalid_code"),
    (lambda s: s.issue_code(DEMO_PATIENT.id), "no-such-patient", 403, "invalid_code"),
])
def test_wrong_code_and_unknown_patient_look_the_same(client, seeded, make_code, patient_id, status, error):
    response = link(client, make_code(seeded), patient_id=patient_id)
    assert response.status_code == status
    assert response.json() == {"detail": "The patient ID or linking code is incorrect.", "error": error}


def test_expired_reused_and_already_linked_codes_fail(client, seeded):
    expired = seeded.issue_code(DEMO_PATIENT.id, valid_for=timedelta(microseconds=1))
    time.sleep(0.01)
    assert link(client, expired).json()["error"] == "code_expired"

    code = seeded.issue_code(DEMO_PATIENT.id)
    assert link(client, code).status_code == 200
    reused = link(client, code, sub="account-b")
    assert reused.status_code == 409 and reused.json()["error"] == "code_used"
    second = link(client, seeded.issue_code(DEMO_PATIENT.id))
    assert second.status_code == 409 and second.json()["error"] == "account_already_linked"


def test_repeated_wrong_codes_are_rate_limited(client, seeded):
    code = seeded.issue_code(DEMO_PATIENT.id)
    for _ in range(MAX_FAILED_ATTEMPTS):
        assert link(client, "ZZZZ-ZZZZ", sub="attacker").status_code == 403
    locked = link(client, code)
    assert locked.status_code == 429 and locked.json()["error"] == "too_many_attempts"


def test_racing_api_claims_link_exactly_one_account(client, seeded):
    code = seeded.issue_code(DEMO_PATIENT.id)
    barrier = threading.Barrier(4)
    statuses = []

    def claim(sub):
        headers = auth(sub)
        barrier.wait()
        statuses.append(client.post("/api/me/link", headers=headers,
                                    json={"patient_id": DEMO_PATIENT.id, "link_code": code}).status_code)

    threads = [threading.Thread(target=claim, args=(f"racer-{n}",)) for n in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert sorted(statuses) == [200, 409, 409, 409]


def test_malformed_link_request_is_rejected(client):
    assert client.post("/api/me/link", headers=auth(), json={"patient_id": DEMO_PATIENT.id}).status_code == 422
    assert client.post("/api/me/link", headers=auth(),
                       json={"patient_id": "x", "link_code": "y", "account_sub": "account-z"}).status_code == 422


def test_unconfigured_server_refuses_patient_routes_but_doctor_routes_still_work(tmp_path, seeded):
    with TestClient(create_app(tmp_path, token_verifier=None)) as client:
        assert client.get("/api/me/patient-record", headers=auth()).status_code == 503
        assert client.post("/api/me/link", headers=auth(),
                           json={"patient_id": DEMO_PATIENT.id, "link_code": "AAAA-AAAA"}).status_code == 503
        assert client.get("/api/jobs").status_code == 200  # doctor routes need no token yet


def test_default_factory_reads_firebase_settings_and_fails_closed_without_them(tmp_path, monkeypatch):
    monkeypatch.delenv("PULSEPAK_FIREBASE_PROJECT_ID", raising=False)
    monkeypatch.setattr("main_app.app.verifier_from_settings", lambda: None)
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/api/me/patient-record", headers=auth()).status_code == 503
