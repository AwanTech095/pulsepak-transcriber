# Firebase setup for the native patient app

The Android code is prepared for Firebase Authentication. The Firebase project
and `google-services.json` are configured on the current development PC; the
JSON is intentionally absent from Git, so another clone still needs it. Do
not use real patient information during this setup.

## Create the development project

1. Sign in at https://console.firebase.google.com/ with the Google account the
   team will use. Google currently requires two-step verification for this
   account before the console can be opened; the account owner must enable it.
2. Create a project named **PulsePak Development**. Analytics is not required
   for this authentication milestone.
3. Add an **Android app** with package name **`pk.pulsepak.mobile`**. The
   nickname is optional. Download its `google-services.json`.
4. Put the file at `mobile/app/google-services.json` in this worktree. This
   file is ignored by Git and must be shared privately with the other developer
   if they build the Android app. Do not place an Admin SDK service-account key
   in the Android app.
5. In Firebase Console, open **Authentication → Sign-in method** and enable
   **Email/Password**. Do not enable other providers yet.
6. Rebuild and install the Android app from `mobile/` with `gradlew.bat
   :app:installDebug`, or use Android Studio's Run button. The Google services
   Gradle plugin applies automatically when the JSON file is present.

## First test

1. On the app, tap **Set up account**, enter a test email and password of at
   least six characters, then tap **Create account**.
2. Open the email verification link in that inbox. Return to the app and sign
   in through its native screen. The app should show **Account connected** and
   **No patient record is linked to this account yet**.
3. Sign out and sign in again. Test a wrong password and password-reset email.
   No fictional patient should appear for a newly created account.

The current code does not send a Firebase token to FastAPI. Patient linking
and record access will be connected when the partner's backend contract is
ready. The backend must verify a Firebase **ID token**, then use its verified
`sub` as the account ID. Firebase Authentication stores the login identity;
PulsePak's patient records remain in PulsePak's own backend/FHIR workflow.

## Observed local result, 8 December 2026

The configured APK built and installed on the Redmi Note 11. The user created
an account, followed the email verification link and signed in through the
native form. They reported **Account connected** and **No patient record is
linked to this account yet**. An ADB UI check independently confirmed those
screen elements, including **Sign out**, without reading the email or
password. Password-reset and failed-login behavior have not been tested live.
