# PulsePak Android

For the cable-free presentation, follow [DEMO_RUNBOOK.md](DEMO_RUNBOOK.md).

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
The sign-in design uses native Firebase Authentication with email and password.
See [FIREBASE_SETUP.md](FIREBASE_SETUP.md) to create the development project and
add `app/google-services.json`. Until that file is present, the app builds but
shows a configuration message instead of authenticating. Registration sends an
email verification link; only verified accounts can reach the unlinked account
screen. Password reset and sign-out are included. A live sign-up, email
verification and sign-in test passed on the Redmi on 8 December 2026; the
account reached the unlinked state. Tap **Preview fictional patient demo**, then Open
demo to view the separate fictional patient's home screen.
Tap Sample visit record to open visit details. Google and Urdu are not connected
yet. Back returns to the previous screen.
The signed-in app now calls the authenticated FastAPI patient endpoints. An
unlinked account can enter a clinic-provided patient ID and one-time code;
after linking, the home and visit screens load that account's server record.
The separate preview still works without a server. The seeded record is
fictional, and FHIR integration is still pending.

For a USB-connected debug run, start the backend with
`PULSEPAK_FIREBASE_PROJECT_ID=pulsepak-development`, then run
`adb reverse tcp:8001 tcp:8001` before launching the app. The debug app uses
`http://127.0.0.1:8001`; release builds have no server URL and must be
configured for HTTPS before deployment. Run `backend/seed_patient_demo.py`
in your own terminal to get a one-time code for patient ID
`demo-patient-001`. Do not send that code in chat or commit it. The account
must have a verified email before the Android UI requests a Firebase ID token.

For the cable-free presentation, put the PC and phone on the same Wi-Fi network.
Find the PC Wi-Fi IPv4 address with `ipconfig` if needed. Start the patient-only LAN server from the repo
root (the ignored `backend/.env` must contain
`PULSEPAK_FIREBASE_PROJECT_ID=pulsepak-development`):

```powershell
.\backend\.venv\Scripts\python.exe backend\run_patient_lan_demo.py
```

The launcher prints the **Demo connection** URL for the phone based on the
laptop's current network address. If it picks the wrong adapter, pass
`--host <PC-Wi-Fi-IPv4>` explicitly. This serves only authenticated patient routes on port 8015. The transcriber
server remains local to the PC. Build the debug APK for that network with
`cd mobile` and `./gradlew.bat :app:assembleDebug -PpatientApiHost=192.168.1.2`.
The app's **Demo connection** control can change the PC's local address later
without rebuilding; enter only the printed PC IPv4 address (for example,
`10.192.190.108`). The app adds `http://` and port `8015`. The backend must be
running whenever the app fetches patient data. The phone needs internet for
Firebase sign-in, and it needs the same local network as the PC for patient
data. A cold debug launch shows a short branded splash and starts at sign-in;
the previously linked patient is loaded after signing in, with no second code.
If a network request fails, use **Refresh record** or **Demo connection**;
it is not treated as an unlinked account.

An additional staged-consultation demo can be published from an approved
transcript and approved clinical draft. On this development machine,
`recording_3.mp4` was published as Farhan Qureshi with short patient ID
`PP-DEMO-003`. The recording's UUID is a processing job ID, not a patient ID.
Its source is the sibling prototype's local SQLite database; that database is
ignored and is not included in Git. The publisher reads the approved snapshot,
checks its evidence and copies only the name, complaint summary and supported
measurements into this backend's demo patient table. It leaves historical
medicines and follow-up empty because they are not patient instructions.

To link your verified account to this staged record, run from the repository
root in your own terminal:

```powershell
.\backend\.venv\Scripts\python.exe backend\issue_patient_code.py --patient-id PP-DEMO-003
```

Enter the printed patient ID and single-use code in the Android app. The code
expires after 72 hours. If the source database needs to be published again,
run this from the repository root:

```powershell
.\backend\.venv\Scripts\python.exe backend\publish_demo_patient.py --source-db '..\pulsepak-transcriber\data\main_app\jobs.sqlite3' --job-id 5ac7eaa3-5b4b-474e-82b9-6e976c4d961a --patient-id PP-DEMO-003
```
The previous Keycloak browser sign-in experiment was removed from the Android
app; `infra/keycloak/` remains historical local development setup, not the
selected mobile authentication path. Phone/SMS sign-in is a later access method
for patients without email. Patients without either need a clinic-assisted
enrolment and recovery design.
