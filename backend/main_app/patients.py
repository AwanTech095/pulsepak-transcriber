"""Fictional patient records, Firebase account links and one-time linking codes.

Demo storage in the existing SQLite file; not FHIR, not a clinical publication
workflow. Codes are stored only as salted scrypt hashes and never logged.
An account is linked only by consuming a valid code, never by name or phone.
"""

import hashlib
import hmac
import json
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime, timedelta, timezone
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field

CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O or 1/I lookalikes
CODE_LENGTH = 8
MAX_FAILED_ATTEMPTS = 5
SCRYPT = {"n": 2 ** 14, "r": 8, "p": 1, "dklen": 32}


class RecordModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Observation(RecordModel):
    name: str = Field(min_length=1)
    value: str = Field(min_length=1)
    unit: str | None


class Medicine(RecordModel):
    name: str = Field(min_length=1)
    instructions: str = Field(min_length=1)


class Visit(RecordModel):
    id: str = Field(min_length=1)
    date: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    clinician: str | None
    summary: str = Field(min_length=1)
    observations: list[Observation]


class PatientRecord(RecordModel):
    """Patient-facing contract from docs/PARTNER_BACKEND_HANDOFF.md."""
    id: str = Field(min_length=1, max_length=64)
    name: str = Field(min_length=1)
    registration: str = Field(min_length=1)
    latestVisit: Visit | None
    medicines: list[Medicine]
    nextFollowUp: str | None = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    demo: bool


# Fictional example from the FYP report. Empty medicines and null follow-up are
# deliberate: nothing is inferred that the example does not state.
DEMO_PATIENT = PatientRecord(
    id="demo-patient-001",
    name="Ayesha Bibi",
    registration="PP-000482",
    latestVisit=Visit(
        id="demo-visit-001",
        date="2026-06-20",
        clinician="Dr. Sana Malik",
        summary="Fatigue and body aches.",
        observations=[
            Observation(name="Blood pressure", value="132/86", unit="mmHg"),
            Observation(name="Blood glucose", value="182", unit="mg/dL"),
        ],
    ),
    medicines=[],
    nextFollowUp=None,
    demo=True,
)


class LinkOutcome(str, Enum):
    LINKED = "linked"
    ACCOUNT_ALREADY_LINKED = "account_already_linked"
    INVALID_CODE = "invalid_code"  # also unknown patient ID: same answer, no enumeration
    CODE_EXPIRED = "code_expired"
    CODE_USED = "code_used"
    PATIENT_ALREADY_LINKED = "patient_already_linked"
    TOO_MANY_ATTEMPTS = "too_many_attempts"


def normalize_code(code: str) -> str:
    return "".join(character for character in code.upper() if character not in " -")


def _hash_code(code: str, salt: bytes) -> bytes:
    return hashlib.scrypt(normalize_code(code).encode("ascii", "replace"), salt=salt, **SCRYPT)


def _utc(clock):
    return clock().astimezone(timezone.utc)


class Patients:
    def __init__(self, store, clock=lambda: datetime.now(timezone.utc)):
        self.db = store.db
        self.clock = clock
        with closing(self._connect()) as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS patients (
                id TEXT PRIMARY KEY, payload TEXT NOT NULL, is_demo INTEGER NOT NULL,
                failed_link_attempts INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL, updated_at TEXT NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS patient_accounts (
                account_sub TEXT PRIMARY KEY,
                patient_id TEXT NOT NULL UNIQUE REFERENCES patients(id),
                linked_at TEXT NOT NULL)''')
            conn.execute('''CREATE TABLE IF NOT EXISTS patient_link_codes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                patient_id TEXT NOT NULL REFERENCES patients(id),
                salt BLOB NOT NULL, code_hash BLOB NOT NULL,
                created_at TEXT NOT NULL, expires_at TEXT NOT NULL,
                used_at TEXT, used_by_sub TEXT)''')
            conn.execute('CREATE INDEX IF NOT EXISTS patient_link_codes_patient '
                         'ON patient_link_codes(patient_id)')

    def _connect(self):
        conn = sqlite3.connect(self.db, timeout=10, isolation_level=None)
        conn.execute('PRAGMA foreign_keys = ON')
        return conn

    def upsert_patient(self, record: PatientRecord):
        record = PatientRecord.model_validate(record.model_dump())
        now = _utc(self.clock).isoformat()
        with closing(self._connect()) as conn:
            conn.execute('''INSERT INTO patients (id, payload, is_demo, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?) ON CONFLICT(id) DO UPDATE SET
                payload=excluded.payload, is_demo=excluded.is_demo, updated_at=excluded.updated_at''',
                         (record.id, record.model_dump_json(), int(record.demo), now, now))

    def issue_code(self, patient_id: str, valid_for: timedelta = timedelta(hours=72)) -> str:
        """Create a one-time code; returns it ONCE. Earlier unused codes stay valid
        until they expire. Issuing a code also clears the failed-attempt lock."""
        if valid_for <= timedelta(0):
            raise ValueError("Code lifetime must be positive.")
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))
        salt = secrets.token_bytes(16)
        now = _utc(self.clock)
        with closing(self._connect()) as conn:
            conn.execute('BEGIN IMMEDIATE')
            try:
                if conn.execute('SELECT 1 FROM patients WHERE id=?', (patient_id,)).fetchone() is None:
                    raise KeyError("Unknown patient ID.")
                conn.execute('INSERT INTO patient_link_codes (patient_id, salt, code_hash, created_at, '
                             'expires_at) VALUES (?, ?, ?, ?, ?)',
                             (patient_id, salt, _hash_code(code, salt), now.isoformat(),
                              (now + valid_for).isoformat()))
                conn.execute('UPDATE patients SET failed_link_attempts=0 WHERE id=?', (patient_id,))
                conn.execute('COMMIT')
            except BaseException:
                conn.execute('ROLLBACK')
                raise
        return f"{code[:4]}-{code[4:]}"

    def claim(self, account_sub: str, patient_id: str, code: str) -> LinkOutcome:
        """Atomically verify and consume a code, then link the account to the patient."""
        if not account_sub:
            raise ValueError("A verified account ID is required.")
        now = _utc(self.clock)
        with closing(self._connect()) as conn:
            conn.execute('BEGIN IMMEDIATE')  # serialises concurrent claims
            try:
                outcome = self._claim(conn, account_sub, patient_id, code, now)
                conn.execute('COMMIT')
            except BaseException:
                conn.execute('ROLLBACK')
                raise
        return outcome

    def _claim(self, conn, account_sub, patient_id, code, now):
        if conn.execute('SELECT 1 FROM patient_accounts WHERE account_sub=?', (account_sub,)).fetchone():
            return LinkOutcome.ACCOUNT_ALREADY_LINKED
        patient = conn.execute('SELECT failed_link_attempts FROM patients WHERE id=?',
                               (patient_id,)).fetchone()
        if patient is None:
            _hash_code(code, b"\0" * 16)  # similar timing for unknown patient IDs
            return LinkOutcome.INVALID_CODE
        if patient[0] >= MAX_FAILED_ATTEMPTS:
            return LinkOutcome.TOO_MANY_ATTEMPTS
        match = None
        for row_id, salt, expected, expires_at, used_at in conn.execute(
                'SELECT id, salt, code_hash, expires_at, used_at FROM patient_link_codes '
                'WHERE patient_id=?', (patient_id,)).fetchall():
            if hmac.compare_digest(_hash_code(code, salt), expected):
                match = (row_id, expires_at, used_at)
                break
        if match is None:
            conn.execute('UPDATE patients SET failed_link_attempts=failed_link_attempts+1 WHERE id=?',
                         (patient_id,))
            return LinkOutcome.INVALID_CODE
        row_id, expires_at, used_at = match
        if used_at is not None:
            return LinkOutcome.CODE_USED
        if datetime.fromisoformat(expires_at) <= now:
            return LinkOutcome.CODE_EXPIRED
        if conn.execute('SELECT 1 FROM patient_accounts WHERE patient_id=?', (patient_id,)).fetchone():
            return LinkOutcome.PATIENT_ALREADY_LINKED  # code is left unused
        conn.execute('UPDATE patient_link_codes SET used_at=?, used_by_sub=? WHERE id=? AND used_at IS NULL',
                     (now.isoformat(), account_sub, row_id))
        conn.execute('INSERT INTO patient_accounts (account_sub, patient_id, linked_at) VALUES (?, ?, ?)',
                     (account_sub, patient_id, now.isoformat()))
        conn.execute('UPDATE patients SET failed_link_attempts=0 WHERE id=?', (patient_id,))
        return LinkOutcome.LINKED

    def record_for_account(self, account_sub: str) -> PatientRecord | None:
        """The only read path: the patient linked to this verified account, or None."""
        with closing(self._connect()) as conn:
            row = conn.execute('SELECT p.payload FROM patient_accounts a JOIN patients p '
                               'ON p.id = a.patient_id WHERE a.account_sub=?', (account_sub,)).fetchone()
        return PatientRecord.model_validate(json.loads(row[0])) if row else None

    def unlink_patient(self, patient_id: str) -> bool:
        """Operator-only reset for demo rehearsal; not exposed over HTTP."""
        with closing(self._connect()) as conn:
            return conn.execute('DELETE FROM patient_accounts WHERE patient_id=?',
                                (patient_id,)).rowcount > 0
