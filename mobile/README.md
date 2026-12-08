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
The fields are UI only. Tap Sign in, then Open demo to view a fictional patient's
home screen. Tap Sample visit record to open visit details. Phone and PIN are
not checked. Google, Urdu, forgot PIN and setup show an unavailable message.
Back returns to the previous screen. No real account,
patient records, network connectivity or FHIR integration is implemented yet.
