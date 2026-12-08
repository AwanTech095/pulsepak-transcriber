"""Patient-link storage and seed script; synthetic data only, no network."""

import re
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

import pytest

import seed_patient_demo
from main_app.patients import DEMO_PATIENT, MAX_FAILED_ATTEMPTS, LinkOutcome, Patients
from transcriber.store import Store

CODE = re.compile(r"^[A-HJ-NP-Z2-9]{4}-[A-HJ-NP-Z2-9]{4}$")


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 8, 12, 0, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def patients(tmp_path, clock):
    store = Patients(Store(tmp_path, recover=False), clock)
    store.upsert_patient(DEMO_PATIENT)
    return store


def test_demo_record_matches_handoff_contract():
    assert DEMO_PATIENT.model_dump() == {
        "id": "demo-patient-001", "name": "Ayesha Bibi", "registration": "PP-000482",
        "latestVisit": {"id": "demo-visit-001", "date": "2026-06-20", "clinician": "Dr. Sana Malik",
                        "summary": "Fatigue and body aches.",
                        "observations": [{"name": "Blood pressure", "value": "132/86", "unit": "mmHg"},
                                         {"name": "Blood glucose", "value": "182", "unit": "mg/dL"}]},
        "medicines": [], "nextFollowUp": None, "demo": True}


def test_codes_are_readable_and_never_stored_in_plain_text(patients, tmp_path):
    codes = {patients.issue_code(DEMO_PATIENT.id) for _ in range(5)}
    assert len(codes) == 5 and all(CODE.match(code) for code in codes)
    raw = (tmp_path / "jobs.sqlite3").read_bytes()
    for code in codes:
        assert code.encode() not in raw and code.replace("-", "").encode() not in raw


def test_account_links_once_with_valid_code_and_reads_only_its_record(patients):
    code = patients.issue_code(DEMO_PATIENT.id)
    assert patients.record_for_account("account-a") is None
    assert patients.claim("account-a", DEMO_PATIENT.id, code) == LinkOutcome.LINKED
    record = patients.record_for_account("account-a")
    assert record == DEMO_PATIENT and record.medicines == [] and record.nextFollowUp is None
    assert patients.record_for_account("account-b") is None


def test_code_input_is_case_and_separator_tolerant(patients):
    code = patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-a", DEMO_PATIENT.id, " " + code.replace("-", "").lower()) == LinkOutcome.LINKED


def test_reused_code_and_second_account_are_rejected(patients):
    code = patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-a", DEMO_PATIENT.id, code) == LinkOutcome.LINKED
    assert patients.claim("account-b", DEMO_PATIENT.id, code) == LinkOutcome.CODE_USED
    fresh = patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-b", DEMO_PATIENT.id, fresh) == LinkOutcome.PATIENT_ALREADY_LINKED
    assert patients.record_for_account("account-b") is None
    # The rejected claim left the fresh code unused: after an operator unlink it still works.
    assert patients.unlink_patient(DEMO_PATIENT.id)
    assert patients.claim("account-b", DEMO_PATIENT.id, fresh) == LinkOutcome.LINKED
    assert patients.record_for_account("account-a") is None


def test_linked_account_cannot_claim_again(patients):
    first, second = patients.issue_code(DEMO_PATIENT.id), patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-a", DEMO_PATIENT.id, first) == LinkOutcome.LINKED
    assert patients.claim("account-a", DEMO_PATIENT.id, second) == LinkOutcome.ACCOUNT_ALREADY_LINKED


def test_wrong_code_and_unknown_patient_give_the_same_answer(patients):
    code = patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-a", DEMO_PATIENT.id, "AAAA-AAAA") == LinkOutcome.INVALID_CODE
    assert patients.claim("account-a", "no-such-patient", code) == LinkOutcome.INVALID_CODE
    assert patients.record_for_account("account-a") is None


def test_expired_code_is_rejected(patients, clock):
    code = patients.issue_code(DEMO_PATIENT.id, timedelta(hours=1))
    clock.now += timedelta(hours=1)
    assert patients.claim("account-a", DEMO_PATIENT.id, code) == LinkOutcome.CODE_EXPIRED
    with pytest.raises(ValueError):
        patients.issue_code(DEMO_PATIENT.id, timedelta(0))


def test_repeated_wrong_codes_lock_linking_until_a_new_code_is_issued(patients):
    code = patients.issue_code(DEMO_PATIENT.id)
    for _ in range(MAX_FAILED_ATTEMPTS):
        assert patients.claim("attacker", DEMO_PATIENT.id, "ZZZZ-ZZZZ") == LinkOutcome.INVALID_CODE
    assert patients.claim("account-a", DEMO_PATIENT.id, code) == LinkOutcome.TOO_MANY_ATTEMPTS
    new_code = patients.issue_code(DEMO_PATIENT.id)
    assert patients.claim("account-a", DEMO_PATIENT.id, new_code) == LinkOutcome.LINKED


def test_racing_claims_cannot_both_succeed(tmp_path, clock):
    Patients(Store(tmp_path, recover=False), clock).upsert_patient(DEMO_PATIENT)
    code = Patients(Store(tmp_path, recover=False), clock).issue_code(DEMO_PATIENT.id)
    for attempt in range(3):
        barrier = threading.Barrier(4)
        results = []

        def claim(sub):
            store = Patients(Store(tmp_path, recover=False), clock)  # separate connections
            barrier.wait()
            results.append(store.claim(sub, DEMO_PATIENT.id, code))

        threads = [threading.Thread(target=claim, args=(f"racer-{attempt}-{n}",)) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert results.count(LinkOutcome.LINKED) == (1 if attempt == 0 else 0)
        assert all(result in {LinkOutcome.LINKED, LinkOutcome.CODE_USED} for result in results)
    with sqlite3.connect(tmp_path / "jobs.sqlite3") as conn:
        assert conn.execute("SELECT COUNT(*) FROM patient_accounts").fetchone()[0] == 1


def test_links_survive_restart(tmp_path, clock):
    first = Patients(Store(tmp_path, recover=False), clock)
    first.upsert_patient(DEMO_PATIENT)
    assert first.claim("account-a", DEMO_PATIENT.id, first.issue_code(DEMO_PATIENT.id)) == LinkOutcome.LINKED
    assert Patients(Store(tmp_path, recover=False), clock).record_for_account("account-a") == DEMO_PATIENT


def test_invalid_records_are_refused(patients):
    with pytest.raises(ValueError):
        patients.upsert_patient(DEMO_PATIENT.model_copy(update={"nextFollowUp": "soon"}))
    with pytest.raises(KeyError):
        patients.issue_code("no-such-patient")


def test_seed_script_prints_one_working_code_and_can_reset(tmp_path, capsys):
    seed_patient_demo.main(["--data-dir", str(tmp_path), "--hours", "1"])
    output = capsys.readouterr().out
    code = re.search(r"Link code\s*:\s*(\S+)", output).group(1)
    assert CODE.match(code) and "demo-patient-001" in output
    store = Patients(Store(tmp_path, recover=False))
    assert store.claim("account-a", DEMO_PATIENT.id, code) == LinkOutcome.LINKED

    seed_patient_demo.main(["--data-dir", str(tmp_path), "--unlink"])
    output = capsys.readouterr().out
    assert "Removed the existing account link" in output
    assert store.record_for_account("account-a") is None
    new_code = re.search(r"Link code\s*:\s*(\S+)", output).group(1)
    assert new_code != code
    assert store.claim("account-b", DEMO_PATIENT.id, new_code) == LinkOutcome.LINKED
