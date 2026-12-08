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
No server patient record or FHIR integration is implemented yet.
The previous Keycloak browser sign-in experiment was removed from the Android
app; `infra/keycloak/` remains historical local development setup, not the
selected mobile authentication path. Phone/SMS sign-in is a later access method
for patients without email. Patients without either need a clinic-assisted
enrolment and recovery design.
