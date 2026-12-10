# PulsePak phone demo (no USB cable)

Use the staged Farhan Qureshi record (`PP-DEMO-003`). It is already linked to
the verified Firebase account used in rehearsal. Do not enter a linking code
again.

## Before the presentation

1. Turn on mobile data and the phone hotspot. Connect the **laptop Wi-Fi to that
   hotspot**. Keep the laptop awake and the hotspot on throughout the demo.
2. On the laptop, open PowerShell in `pulsepak-mobile-branch` and run:

   ```powershell
   .\backend\.venv\Scripts\python.exe backend\run_patient_lan_demo.py
   ```

3. Leave that terminal running. It prints a line like
   `On the phone, set Demo connection to http://10.192.190.108:8015`.
4. In PulsePak on the phone, tap **Demo connection** on the sign-in screen.
   Enter only the laptop IP from that line, e.g. `10.192.190.108`, then Save.
   The app adds the protocol and port itself. If the IP changes after reconnecting
   the hotspot, restart the server and update this field.
5. Open the app fresh for the presentation: PulsePak logo appears briefly,
   followed by sign-in. Sign in with the verified demo email and password.
   Farhan's home and visit details should appear; the backend remembers the link.

The phone uses mobile data for Firebase sign-in and the hotspot's local network
to read the patient record from the laptop. The laptop also needs internet to
fetch Firebase signing keys when verifying a new token. The displayed patient
record is staged demo data, not a FHIR-published production record.

## If something fails

- **Cannot reach Firebase:** check that a normal website opens on the phone's
  mobile data, then retry sign-in.
- **Email/password error:** check the verified demo account credentials; do not
  create a different account for Farhan.
- **Cannot reach patient server:** confirm the server terminal is still running,
  both devices are on the phone hotspot, and **Demo connection** shows the IP
  printed by the server. The app offers **Refresh record**; a network error does
  not mean the account link was lost.
- **Demo connection rejects the value:** enter only four IP numbers with dots,
  e.g. `10.192.190.108`, replacing the entire field.

The debug APK is at `mobile/app/build/outputs/apk/debug/app-debug.apk`. The
server address can be changed in the app without building or installing it again.
