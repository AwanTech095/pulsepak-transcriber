# PulsePak backend handoff: authenticated patient demo

**For:** the teammate implementing FastAPI with Claude Code

**Starting branch:** `feature/mobile-app`

**Own branch:** `feature/backend-patient-link` (create from the latest `feature/mobile-app`)
**Goal:** let a self-registered mobile account claim one fictional consultation with a patient ID and one-time code, then read only its linked record.

## Current project state

- The existing doctor web app and FastAPI backend handle consultation audio, Urdu/Punjabi/English transcription, English translation, versioned transcript review/approval, separate speaker detection, and clinical extraction with its own review/approval. The relevant code is in `backend/main_app/`; read `backend/main_app/app.py`, `reviews.py`, `clinical_runs.py`, and `clinical_schema.py` before editing.
- The backend currently stores jobs and review/draft data in SQLite. It does **not** have authenticated patient accounts, patient-ID linkage, a publication workflow, HAPI FHIR persistence, or a patient-facing record endpoint. Approval of a transcript or clinical draft is **not** authorization to show it to a patient.
- The Android app is in `mobile/`. It has approved sign-in, patient home and visit-details screens. They currently display the same local fictional `DemoPatientData.patient` from `mobile/app/src/main/java/pk/pulsepak/mobile/PatientRecord.kt`. No Android API client or working authentication exists yet.
- A local Keycloak development Compose setup is in `infra/keycloak/`. The other teammate is running/configuring Keycloak on their PC. You do **not** need Docker, WSL, Keycloak or Android Studio to implement and test the backend slice on your laptop. Do not add a runtime authentication bypass to compensate for not having Keycloak locally.
- The current FastAPI launcher `backend/run_main_app.py` binds to `127.0.0.1:8001`. Android connectivity across Wi-Fi will be handled during joint integration. The local OpenAI key belongs only in ignored `backend/.env`; these backend tests should not call OpenAI.

## Demo workflow to support

1. A consultation exists in the doctor's workflow. For this milestone, seed **fictional** patient/visit data; do not automatically publish existing recording or extraction data.
2. A new account signs in through Keycloak. Any account may exist with no linked patient; it must receive an unlinked state.
3. The account submits a patient ID and a single-use, expiring linking code supplied by the clinic.
4. FastAPI validates the access token, obtains the immutable Keycloak account ID from its `sub` claim, validates and consumes the code in one transaction, and links that `sub` to the patient ID.
5. Future requests for that account retrieve only the linked patient record. Another account cannot claim or read it.

Never match a record to an account by name, phone number, registration number alone, or a caller-supplied account ID.

## Backend work to implement

### 1. Token verification

Create a reusable FastAPI authentication dependency. It must:

- Require `Authorization: Bearer <access token>` on new patient endpoints.
- Discover Keycloak's JWKS from the configured issuer, cache the public keys with reasonable refresh/rotation behavior, and verify the JWT signature and allowed algorithm.
- Validate expiry, exact issuer and the configured API audience. Reject malformed, absent, expired, wrong-issuer, wrong-audience and invalid-signature tokens. Use the verified `sub` as the account ID.
- Read settings from environment variables such as `PULSEPAK_OIDC_ISSUER` and `PULSEPAK_OIDC_AUDIENCE`. Document them in an example file; commit no real tokens, private keys or credentials.
- Allow injection of a mock JWKS/token verifier in tests, but keep production routes fail-closed when configuration is absent.

The `pulsepak-dev` realm and public `pulsepak-android` client now exist in
`infra/keycloak/pulsepak-dev-realm.json`. The issuer is
`http://<reachable-keycloak-host>:8080/realms/pulsepak-dev`; the final hostname
and API audience will be agreed during integration. Do not hard-code
`localhost` or our LAN IP in application logic. Keycloak publishes discovery
and signing keys at `/realms/{realm}/.well-known/openid-configuration` and its
`jwks_uri`.

### 2. Patient linking and storage

Use the project's current SQLite pattern for this demonstration; do not wait for PostgreSQL or FHIR. Add narrowly scoped storage for:

- A stable internal patient ID and a fictional patient record.
- Keycloak account `sub` to patient ID mapping, unique for this first one-account-per-patient demo.
- Linking codes stored as hashes, with patient ID, expiry, used-at state and a one-time atomic claim.

Provide a **local seed script or test fixture** that creates one fictional patient record and a linking code for demonstration. Code issuance must not become a public unauthenticated endpoint. Do not log a code or token. It is acceptable for the local seed command to print a newly generated demo code once to its operator; do not write it to Git.

### 3. Patient endpoints

- `GET /api/me/patient-record`: authenticated. Return `{ "status": "unlinked", "patient": null }` for an account without a link; return `{ "status": "linked", "patient": {...} }` for a linked account. Never take a patient ID in this read request.
- `POST /api/me/link`: authenticated. Body `{ "patient_id": "...", "link_code": "..." }`. Verify patient and code, expiry and unused status; consume and link atomically. Return a clear success response. Reject wrong, expired, reused or already-claimed codes without exposing another patient's data.

Use an app-appropriate JSON error with HTTP 401 for invalid authentication and 403/404/409 as appropriate for linking and authorization conditions. Do not change existing doctor routes to require tokens in this milestone; that migration is separate work.

### 4. Response contract for the fictional example

Return a generic visit/observation shape (the Android fixed fields can be mapped later):

```json
{
  "status": "linked",
  "patient": {
    "id": "demo-patient-001",
    "name": "Ayesha Bibi",
    "registration": "PP-000482",
    "latestVisit": {
      "id": "demo-visit-001",
      "date": "2026-06-20",
      "clinician": "Dr. Sana Malik",
      "summary": "Fatigue and body aches.",
      "observations": [
        {"name": "Blood pressure", "value": "132/86", "unit": "mmHg"},
        {"name": "Blood glucose", "value": "182", "unit": "mg/dL"}
      ]
    },
    "medicines": [],
    "nextFollowUp": null
  }
}
```

This is a **fictional report example**, not a record fetched from clinical extraction. Preserve `[]` and `null` when medicine instructions or follow-up information are unavailable. Do not infer diagnoses, medicines, doses or follow-up dates. Consider a response field or internal flag identifying the seed as demo data.

## Tests and handoff

Run local backend tests with synthetic signed tokens and a mock JWKS. At minimum verify:

1. No token, invalid signature, expired token, wrong issuer and wrong audience are rejected.
2. Valid account A initially gets the unlinked response.
3. A links with the correct patient ID/code and then reads the fictional record.
4. Wrong, expired and reused codes fail; two claims racing cannot both succeed.
5. Valid account B cannot read A's record or claim the same patient.
6. Existing consultation/review routes still pass their relevant tests.

Document how to install any new Python dependency and run the specific tests. Do not claim live Keycloak verification until we test a real token together.

Before work: `git fetch origin`, `git switch feature/mobile-app`, `git pull`, then `git switch -c feature/backend-patient-link`. Work on that branch and push it; do not push directly to `feature/mobile-app` or `main`. Send us the branch name, endpoint examples, configuration names, seed/run commands, and test results. Do not commit `.env`, databases, recordings, generated outputs, access tokens or private keys.

## Boundaries for later integration

We will connect Android sign-in and the patient-link screen after this backend contract is ready. HAPI FHIR, PostgreSQL, clinician-controlled publication of approved clinical data, production hosting and health-worker screens are separate milestones. When real publication is added, link the reviewed clinical revision to a patient ID explicitly; a draft or merely approved transcript must never appear automatically in the patient app.
