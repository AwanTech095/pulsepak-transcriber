# PulsePak Android

Native Android patient app under development in Kotlin and Jetpack Compose.
The current milestone includes the approved report-inspired sign-in screen,
a patient home preview and a visit details screen. They use the project's white
logo and navy/blue styling.
Both patient screens read the same fictional record from
`app/src/main/java/pk/pulsepak/mobile/PatientRecord.kt`.
See [DEMO_SCOPE.md](DEMO_SCOPE.md) for the project plan.

Open this folder in Android Studio, let Gradle sync, select a connected phone,
and run the `app` configuration. On 7 December the debug APK built and installed
on the connected Redmi Note 11 (Android 13), and Android reported the activity
visible. The launch screen should read "PulsePak" and "Connected care. Every visit."

The first build may download Gradle and Android dependencies. If the SDK is not
found, configure the local Android SDK in Android Studio; do not commit local paths.
## Firebase sign-in and backend record (9 December 2026)

Sign in uses native Firebase Authentication (email/password) in project
`pulsepak-development`. **Set up account** creates an account from the typed
email and password; **Forgot password?** sends Firebase's reset email. After
sign-in the app calls the backend with the Firebase ID token:

- `GET /api/me/patient-record`: linked accounts see the existing home and visit
  screens filled from the server; unlinked accounts see **Link your record**.
- `POST /api/me/link`: patient ID + one-time clinic link code.

**Preview fictional patient demo** still opens the local fixture without an account.
Google sign-in, Urdu and phone/SMS access are not connected yet.

### Setup on a new machine

1. Ask the team for `google-services.json` (or download it from the Firebase
   console: Project settings > Your apps > PulsePak Mobile App) and put it in
   `mobile/app/`. It is Git-ignored; do not commit it.
2. Run the backend from `backend/` with `PULSEPAK_FIREBASE_PROJECT_ID=pulsepak-development`
   (see `docs/backend-patient-link.md`) and seed a code with `python seed_patient_demo.py`.
3. Connect the phone by USB with debugging on (Xiaomi: also enable **Install via USB**)
   and run `adb reverse tcp:8001 tcp:8001` (repeat after reconnecting).
4. Open `mobile/` in Android Studio and run `app`, or `gradlew installDebug`.

The app calls `http://127.0.0.1:8001` by default. To use another address, set
`pulsepak.apiUrl=http://...` in the Git-ignored `mobile/local.properties`. Plain
HTTP is allowed only to 127.0.0.1, localhost and the emulator host 10.0.2.2.

Verified on 9 December on a Xiaomi 23117RA68G (Android 15): sign-up, linking with
the seeded code, and the server record on home and visit details. Fictional data
only; no clinician publication or FHIR integration yet. `infra/keycloak/` remains
historical development setup, not the mobile authentication path.
