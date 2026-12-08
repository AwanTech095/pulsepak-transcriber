# PulsePak backend handoff: authenticated patient demo

**For:** the teammate implementing FastAPI with Claude Code

**Starting branch:** `feature/mobile-app` (pull the updated handoff before continuing authentication work)

**Own branch:** `feature/backend-patient-link` (create from the latest `feature/mobile-app`)
**Goal:** let a self-registered mobile account claim one fictional consultation with a patient ID and one-time code, then read only its linked record.

## Current project state

- The existing doctor web app and FastAPI backend handle consultation audio, Urdu/Punjabi/English transcription, English translation, versioned transcript review/approval, separate speaker detection, and clinical extraction with its own review/approval. The relevant code is in `backend/main_app/`; read `backend/main_app/app.py`, `reviews.py`, `clinical_runs.py`, and `clinical_schema.py` before editing.
- The backend currently stores jobs and review/draft data in SQLite. It does **not** have authenticated patient accounts, patient-ID linkage, a publication workflow, HAPI FHIR persistence, or a patient-facing record endpoint. Approval of a transcript or clinical draft is **not** authorization to show it to a patient.
- The Android app is in `mobile/`. It has approved sign-in, patient home and visit-details screens. They currently display the same local fictional `DemoPatientData.patient` from `mobile/app/src/main/java/pk/pulsepak/mobile/PatientRecord.kt`. No Android API client or working authentication exists yet.
- **Direction changed on 8 December 2026:** the Android sign-in must stay native. The earlier Keycloak configuration in `infra/keycloak/` is not the selected mobile auth path. Pause or discard Keycloak issuer/JWKS implementation. We will use Firebase Authentication email/password first and add phone/SMS access later. You do **not** need Docker, WSL, Keycloak or Android Studio for your backend slice. Do not add a runtime authentication bypass.
- The current FastAPI launcher `backend/run_main_app.py` binds to `127.0.0.1:8001`. Android connectivity across Wi-Fi will be handled during joint integration. The local OpenAI key belongs only in ignored `backend/.env`; these backend tests should not call OpenAI.

## Demo workflow to support

1. A consultation exists in the doctor's workflow. For this milestone, seed **fictional** patient/visit data; do not automatically publish existing recording or extraction data.
2. A new account signs in through the native Android form using Firebase Authentication. Any account may exist with no linked patient; it must receive an unlinked state.
3. The account submits a patient ID and a single-use, expiring linking code supplied by the clinic.
4. FastAPI validates the Firebase ID token, obtains the immutable Firebase user ID from its verified `sub` claim, validates and consumes the code in one transaction, and links that `sub` to the patient ID.
5. Future requests for that account retrieve only the linked patient record. Another account cannot claim or read it.

Never match a record to an account by name, phone number, registration number alone, or a caller-supplied account ID.

## Backend work to implement

### 1. Firebase ID token verification

Create a reusable FastAPI authentication dependency. It must:

- Require `Authorization: Bearer <Firebase ID token>` on new patient endpoints. This is an **ID token**, not a Firebase API access token or a caller-supplied user ID.
- Verify the token signature against Firebase's published signing keys, allowing only RS256. Validate expiration, issued-at, nonempty `sub`, exact `iss=https://securetoken.google.com/<project-id>` and `aud=<project-id>`. Use the verified `sub` as the account ID. Firebase's [server verification guide](https://firebase.google.com/docs/auth/admin/verify-id-tokens) is the reference.
- Read the Firebase project ID from configuration such as `PULSEPAK_FIREBASE_PROJECT_ID`. Do not hard-code a project ID or trust a token from any other project. Document configuration in an example file; commit no real tokens or private keys.
- Use Firebase Admin SDK verification if it can run with the available project configuration, or a documented standards-compliant JWT verifier using Firebase's signing keys and required claims. Allow dependency injection of a verifier in tests; production routes must fail closed when project configuration is absent.
- The Firebase project has **not** been created/configured in this workspace yet. Do the provider-neutral patient-link work and mocked verification tests now; do not claim a live Firebase test until integration supplies a real project and token.

### 2. Patient linking and storage

Use the project's current SQLite pattern for this demonstration; do not wait for PostgreSQL or FHIR. Add narrowly scoped storage for:

- A stable internal patient ID and a fictional patient record.
- Verified Firebase user `sub` to patient ID mapping, unique for this first one-account-per-patient demo.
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

Run local backend tests with a mocked token verifier or synthetic signed tokens. At minimum verify:

1. No token, invalid signature, expired token, wrong issuer and wrong audience are rejected.
2. Valid account A initially gets the unlinked response.
3. A links with the correct patient ID/code and then reads the fictional record.
4. Wrong, expired and reused codes fail; two claims racing cannot both succeed.
5. Valid account B cannot read A's record or claim the same patient.
6. Existing consultation/review routes still pass their relevant tests.

Document how to install any new Python dependency and run the specific tests. Do not claim live Firebase verification until we test a real token together.

If you already started `feature/backend-patient-link`, **stay on that branch**. Commit or set aside current work, fetch the updated handoff, and adapt only Keycloak-specific authentication code. Keep useful patient-link, storage, endpoint and test work. Push your own branch; do not push directly to `feature/mobile-app` or `main`. Send us the branch name, endpoint examples, configuration names, seed/run commands, and test results. Do not commit `.env`, databases, recordings, generated outputs, tokens or private keys.

## Boundaries for later integration

We will connect Android sign-in and the patient-link screen after this backend contract is ready. HAPI FHIR, PostgreSQL, clinician-controlled publication of approved clinical data, production hosting and health-worker screens are separate milestones. When real publication is added, link the reviewed clinical revision to a patient ID explicitly; a draft or merely approved transcript must never appear automatically in the patient app.
