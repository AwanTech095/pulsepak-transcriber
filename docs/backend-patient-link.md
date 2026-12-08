# Backend: authenticated patient link

Branch `feature/backend-patient-link`, implementing
[the partner handoff](PARTNER_BACKEND_HANDOFF.md). Built one milestone at a time.

| Milestone | State |
| --- | --- |
| 1. Firebase ID-token verification (`backend/main_app/auth.py`) | Implemented (replaced the earlier Keycloak verifier on 8 Dec 2026); mocked-certificate tests pass |
| 2. SQLite patient, account-link and one-time code storage + seed script (`patients.py`, `seed_patient_demo.py`) | Implemented; storage tests pass |
| 3. `GET /api/me/patient-record`, `POST /api/me/link` (`patient_routes.py`) | Implemented; API tests pass |

The mobile sign-in direction changed to native Firebase Authentication
([AUTH_DIRECTION_2026-12-08.md](AUTH_DIRECTION_2026-12-08.md)). Only the token
verifier was replaced; storage, codes, endpoints and their tests were kept.
The development Firebase project is `pulsepak-development`. The Android app
has native email/password sign-in and now sends its Firebase ID token to these
patient endpoints. The backend uses the same project ID from ignored local
configuration. A full phone-to-backend linking run is the integration check.

## 1. Firebase ID-token verification

`TokenVerifier.verify(token)` returns `Account(sub=...)`, where `sub` is the
immutable Firebase user ID. `account_dependency(verifier)` wraps it as a
FastAPI dependency for the patient routes. It follows Firebase's
[third-party JWT verification rules](https://firebase.google.com/docs/auth/admin/verify-id-tokens)
using PyJWT (no Firebase Admin SDK or service-account key needed):

- `Authorization: Bearer <Firebase ID token>` is present; otherwise 401 with `WWW-Authenticate: Bearer`.
  This must be the **ID token** from `FirebaseUser.getIdToken()`, not an access token or user ID.
- Header algorithm is RS256 (rejects `none`, HS256 key confusion) and its `kid` names
  one of Google's published certificates at
  `https://www.googleapis.com/robot/v1/metadata/x509/securetoken@system.gserviceaccount.com`.
- Signature against that certificate's RSA public key.
- Required `exp` (future), `iat` (past), `auth_time` (past), `sub` (nonempty, max 128);
  `aud` exactly the configured project ID (single string);
  `iss` exactly `https://securetoken.google.com/<project-id>`; 30 s clock leeway.

Certificates are cached for the response's `Cache-Control: max-age` (clamped to
30 s-6 h; 5 min if absent). An unknown `kid` (key rotation) triggers an early
refresh, at most once every 30 s, so forged key IDs cannot flood Google.

Not checked: token revocation (that needs the Admin SDK with credentials) and
email verification (`email_verified`); both can be added at integration if wanted.

Errors are JSON `{"detail": "..."}` and never echo the token:

| Condition | Status |
| --- | --- |
| No/invalid/expired/wrong-project token | 401 |
| Project ID missing or malformed (fail closed) | 503 |
| Google certificate endpoint unreachable | 503 |

## 2. Patient storage and linking codes

Tables live in the existing `data/main_app/jobs.sqlite3` (created automatically):

| Table | Holds |
| --- | --- |
| `patients` | Patient ID, validated record JSON, demo flag, failed-attempt counter |
| `patient_accounts` | Firebase user `sub` -> patient ID; both unique (one account per patient) |
| `patient_link_codes` | Patient ID, per-code salt + scrypt hash, expiry, used-at, used-by `sub` |

- Codes are 8 characters without lookalikes (`0/O/1/I`), shown as `XXXX-XXXX`;
  input ignores case, spaces and hyphens. Plain codes are never stored or logged.
- `Patients.claim(sub, patient_id, code)` runs in one `BEGIN IMMEDIATE` transaction:
  verify, consume and link together, so racing claims cannot both succeed.
- Outcomes: `linked`, `account_already_linked`, `invalid_code` (also returned for an
  unknown patient ID, to avoid revealing which IDs exist), `code_expired`, `code_used`,
  `patient_already_linked` (code left unused), `too_many_attempts`.
- After 5 wrong codes for a patient, linking is locked until a new code is issued.
- `record_for_account(sub)` is the only read path; it never takes a patient ID.
- The record follows the handoff contract plus `"demo": true`; `medicines: []` and
  `nextFollowUp: null` are kept, nothing inferred.

### Seed the fictional patient (operator only; no HTTP endpoint)

```powershell
cd backend
python seed_patient_demo.py              # seed Ayesha Bibi + print a new 72 h code once
python seed_patient_demo.py --hours 2    # shorter code lifetime
python seed_patient_demo.py --unlink     # rehearsal reset: remove the account link, new code
python seed_patient_demo.py --data-dir <folder>   # other backend data folder
```

Run it against the same data folder the backend uses. Do not commit or share the code.

## 3. Patient endpoints

Both need `Authorization: Bearer <Firebase ID token>`; responses carry
`Cache-Control: no-store`. Doctor routes are unchanged and still need no token.

### `GET /api/me/patient-record`

No parameters; the account comes only from the token's `sub`.

```json
{"status": "unlinked", "patient": null}
```

```json
{"status": "linked", "patient": {
  "id": "demo-patient-001", "name": "Ayesha Bibi", "registration": "PP-000482",
  "latestVisit": {"id": "demo-visit-001", "date": "2026-06-20", "clinician": "Dr. Sana Malik",
    "summary": "Fatigue and body aches.",
    "observations": [{"name": "Blood pressure", "value": "132/86", "unit": "mmHg"},
                     {"name": "Blood glucose", "value": "182", "unit": "mg/dL"}]},
  "medicines": [], "nextFollowUp": null, "demo": true}}
```

### `POST /api/me/link`

```json
{"patient_id": "demo-patient-001", "link_code": "K7MQ-3XHP"}
```

Success is HTTP 200 with the same body as the linked read above. Failures:

| HTTP | `error` | `detail` (safe to show the patient) |
| --- | --- | --- |
| 401 | (none) | Sign in again (missing/invalid/expired token) |
| 403 | `invalid_code` | Patient ID or code incorrect (also for unknown patient IDs) |
| 403 | `code_expired` | Code expired; ask the clinic for a new one |
| 409 | `code_used` | Code already used |
| 409 | `account_already_linked` | This account already has a patient |
| 409 | `patient_already_linked` | Patient linked to another account |
| 422 | (validation) | Missing/extra fields in the request body |
| 429 | `too_many_attempts` | 5 wrong codes; ask the clinic for a new code |
| 503 | (none) | Sign-in not configured on server, or Google certificates unreachable |

Error bodies are `{"detail": "...", "error": "..."}`; Android should switch on `error`.

### Reaching the backend from the phone

The backend still binds `127.0.0.1:8001` and only accepts `127.0.0.1`/`localhost`
hosts. For a USB-connected phone, forward ports instead of opening the PC to the
network:

```powershell
adb reverse tcp:8001 tcp:8001   # phone's 127.0.0.1:8001 -> this PC's backend
```

The backend itself must reach `www.googleapis.com` over the internet to fetch
Firebase signing certificates. The phone signs in with Firebase directly.

## Configuration

Set in the process environment or `backend/.env` (environment wins):

```
PULSEPAK_FIREBASE_PROJECT_ID=<firebase-project-id>
```

This is the project ID from the Firebase console (not a secret). It must be the
same project the Android app's `google-services.json` belongs to; tokens from
any other project are rejected.

## Install and test

Use the backend's Python environment (shown as `python`; e.g. `backend\.venv\Scripts\python.exe`):

```powershell
python -m pip install -r backend\requirements-app.txt
python -m pip install "pytest>=8.4,<10"
cd backend
python -m pytest tests/test_patient_auth.py tests/test_patient_store.py tests/test_patient_api.py -q
```

Tests generate throwaway RSA keys, sign synthetic tokens and serve them as
self-signed certificates through `httpx.MockTransport`; no network, Firebase or OpenAI access.

## Handoff summary for the mobile team

- Branch: `feature/backend-patient-link` (up to date with `feature/mobile-app` at 504828e).
- Setting: `PULSEPAK_FIREBASE_PROJECT_ID` (environment or `backend/.env`).
- Dependency: `PyJWT[crypto]` (in `requirements-app.txt`).
- Seed: `python seed_patient_demo.py` in `backend/`; run: `python run_main_app.py`.
- Tests: `tests/test_patient_auth.py`, `test_patient_store.py`, `test_patient_api.py`
  (synthetic signed Firebase-style tokens, mock certificate endpoint) plus existing backend suites.
- Integrated locally: the Firebase project ID and Android `getIdToken()` Bearer
  request for record read and one-time linking.
- Not done: clinician publication of real clinical data, tokens on doctor
  routes, HAPI FHIR/PostgreSQL.
