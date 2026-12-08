# PulsePak Android: first demonstration scope

## Firebase sign-in and server record milestone, 9 December 2026

Sign in, Set up account and Forgot password now use native Firebase
Authentication (project `pulsepak-development`). After sign-in the app sends the
Firebase ID token to the backend patient API; unlinked accounts get a new Link
your record screen in the same style, linked accounts see the existing home and
visit screens filled from the server. Existing design kept; only the sign-in
footer and link screen gained padding above the Android 15 navigation bar.
User-confirmed on a Xiaomi 23117RA68G (Android 15): account sign-up, linking
with a seeded one-time code, home and visit details from the backend. Backend
confirmed one account linked and the code consumed. Fictional data only.

## Shared demo data milestone, 8 December 2026

User approved Visit details. Moved the fictional report example into a single
PatientRecord model and DemoPatientData fixture. Home and Visit details receive
the same PatientRecord, including empty medicines and no follow-up. The UI
appearance is unchanged. Debug build passed and updated APK installed/launched
on Redmi Note 11. There is still no server fetch or authenticated record access.

## First launch milestone, 7 December 2026

A minimal Kotlin/Compose project and Gradle wrapper have been created. The debug
APK built successfully, installed on the connected Redmi Note 11 (Android 13),
and Android reported its activity visible. It shows only a basic PulsePak welcome;
the report-style sign-in and patient screens are the next milestones. The first
build used Kotlin's fallback compiler after its daemon connection failed.

## Sign-in visual milestone, 7 December 2026

Implemented the sign-in screen in Kotlin/Compose against the sign-in panel of
the report's mobile design. Reused the web prototype's white PulsePak mark.
The navy gradient, blue wave separators, outlined labelled fields, buttons and
footer were checked in a screenshot from the connected Redmi Note 11. The
debug build passed and the updated APK installed/launched. The phone/PIN fields
accept local input only. All account actions show an unavailable toast: no real
authentication, Google sign-in, Urdu switch or setup flow has been integrated.
The next milestone is a user visual review before building a demo patient home.

## Patient home milestone, 7 December 2026

User approved the report-inspired sign-in visual. Added a clearly labelled
fictional demo entry behind its Sign in button and a patient home screen in the
same navy/blue design language. The screen uses the report's sample Ayesha Bibi
identity/registration and example visit date. Medicines and follow-up show
explicit empty states. It does not show an AI draft as a published record.
Build passed; APK installed on Redmi Note 11, and an ADB screenshot confirmed
the home layout. Visit detail/medication screens and server data remain later
milestones. User visual review of this screen is pending.

## Visit details milestone, 7 December 2026

User approved the home screen. The sample visit card now opens a separate
visit details screen with back navigation. It displays only the fictional
report example: Ayesha Bibi, 20 Jun 2026, Dr. Sana Malik, fatigue and body
aches, BP 132/86 mmHg and glucose 182 mg/dL. Medicines and follow-up are
explicit empty states. The screen is labelled as a fictional example and is
not connected to a clinician-approved publication pipeline. Build passed;
updated APK installed on Redmi Note 11 and the screen was visually inspected
on-device. Await user review before additional mobile screens or integration.

## Tool check, 4 December 2026

Android Studio executable and its bundled Java 21 are present. The local SDK
contains platform android-36.1 and build-tools 36.0.0, 36.1.0 and 37.0.0.
ADB listed no connected devices. Emulator listing did not finish in the current
environment; a configured and runnable virtual device is not yet confirmed.
The first Android app has not yet been built or launched. The operating-system
hardware query was denied, so RAM and virtualization readiness are unknown.

Prepared for the next Wednesday evaluation. This is the agreed first planning
step; Android implementation and backend endpoints have not yet been created.

## Goal

Show a working patient-facing Android application, using a fictional patient, with
a navigation path from a clearly identified demo entry to a visit summary and
medication information. The intended stronger demonstration is that the app
retrieves this sample from a small shared-backend endpoint. If that connection is
not finished, use explicitly identified local demo data and state that honestly.
Do not display an actual AI draft as a published or clinician-approved record.

## Report alignment

- FR-P01: sign-in and access to own records. For this first demo, show the
  report-inspired sign-in UI with an explicitly labelled demo entry. Real
  identity, native Firebase account verification and patient authorization are later
  integration work; a visual screen alone does not fulfill FR-P01.
- FR-P02: approved visit summaries, medication/care instructions and follow-up
  date. Show a fictional approved-example summary and medication details when
  present; use an honest empty state where a value is unavailable.
- The report also specifies Today, reminders, dose responses, questionnaires,
  optional reviewed transcripts and offline access to previously downloaded
  information (FR-P03–P07). These remain later milestones, not demo claims.
- One Kotlin/Jetpack Compose Android app is intended for patient and
  health-worker views; this first slice implements the patient view only.
  OHS Android FHIR SDK is in the report design and its integration will be
  assessed later, not implied by a mock screen or a FastAPI JSON response.

## Screens and demo flow

1. Sign-in: use the report's navy/blue PulsePak branding, logo and entry layout.
   The report image also depicts account setup/PIN and Google options. Only
   expose functionality that is implemented; demo entry must be explicit.
2. Patient home: basic sample identity and access to the latest visit/medicines.
3. Visit summary: consultation date, clinician/facility if provided, readable
   approved-example summary and follow-up date if available.
4. Medication detail or section: medicine name and explicitly provided
   instructions; unknown dosage/frequency remain unknown. Use no inferred dose.

The report's located mobile image shows sign-in/account setup only; a dashboard
and record screen must be designed in the same visual language rather than
claimed to be exact copies of report screens.

## Data boundary and paired work

Agree on a tiny response together before implementation: a stable sample patient
ID and name; visit ID/date; publication/demo status; summary text; optional
clinician, facility and follow-up date; and a list of medication names and
explicit instructions. Agree on empty/error states. This is a proposed application
contract, not yet a FHIR resource specification or a published clinical record.

Developer A/user: Android project, navigation, interface and backend client.
Developer B/partner: inspect existing server, agree/implement the demo response and
begin HAPI FHIR/PostgreSQL investigation on a separate development track.
Together: review screen/data contract, connect a single fictional sample through
the app, test on emulator/device and rehearse a demonstration. Never expose real
patient data through an unauthenticated or demo-only endpoint.

The current local prototype already has transcript review and a separately
approved clinical draft. It does not yet provide an authenticated patient-facing
publication workflow, HAPI FHIR records or a complete patient app. A clinician
draft approval alone is not proof of FHIR publication or authorization.

## Completion checks

- Android application starts on the selected emulator or phone.
- The demo entry opens home, summary and medication details; back navigation works.
- The data source is transparent: backend-connected versus local sample.
- If backend integration is ready, stop/start or change the fictional response
  and confirm the app shows the expected update; handle unavailable server.
- Demonstration uses synthetic data and distinguishes implemented behavior from
  planned FHIR, real identity, reminders and offline mobile features.
- Web transcription/clinical draft remain available for the separate web portion
  of the demonstration. No diarization quality claim is made.

## Development sequence

1. Review and settle this scope and the first response contract.
2. Inspect local Android/Java/SDK tools; create the Android project incrementally.
3. Launch a minimal app and show the user how to run it.
4. Implement patient screens and navigation using a fictional sample.
5. Connect the agreed backend response if ready; test and rehearse together.

Separate Git repository versus shared monorepo is not yet decided. Do not initialize
or push one without the team's choice. Exact presentation date and Android device
availability should be confirmed before scheduling specific day-by-day deadlines.
