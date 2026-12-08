# Mobile authentication direction — 8 December 2026

The patient app must keep native Android sign-in. The browser-based Keycloak
experiment is not the selected mobile path. No Keycloak login or direct grant
should be added to the mobile app or new patient API endpoints.

## Agreed sequence

1. Native email/password sign-in and registration using Firebase Authentication.
   This requires a Firebase project and Android app configuration before live
   authentication can be enabled. No project credentials or configuration have
   been added yet. Until then the sign-in action must not pretend to authenticate.
2. Send the Firebase **ID token** to FastAPI. The backend verifies its signature,
   project, issuer, expiry and user ID before permitting record access.
3. Keep the clinic-issued patient ID and one-time linking code workflow. Link
   the verified Firebase user ID to one internal patient ID; do not match by name
   or email and do not expose a clinical draft automatically.
4. Add native phone/SMS verification as an additional access method for patients
   without email. Link credentials to the same identity where appropriate.
5. Design clinic-assisted enrolment and recovery for patients without a usable
   email address or phone number before offering that path.

The partner may continue patient-link storage, one-time code transactions,
fictional seed data, endpoint contracts and authorization tests. Pause and adapt
Keycloak-specific token verification. See `PARTNER_BACKEND_HANDOFF.md` for the
updated backend contract. Existing Keycloak commits and `infra/keycloak/` are
historical development work; they are not required to run the native preview.
