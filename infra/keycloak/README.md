# PulsePak Keycloak: local development

This local server imports the `pulsepak-dev` realm and the public
`pulsepak-android` client on first start. Android sign-in and FastAPI token
checks are separate later steps.

1. Start Docker Desktop and wait until `docker info` returns a server version.
2. In this folder, copy `.env.example` to `.env` and replace the password.
   The repository ignores `.env`; do not commit credentials.
   For a phone connected by USB with debugging enabled, leave both addresses
   at `127.0.0.1` and run `adb reverse tcp:8080 tcp:8080` after connecting
   the phone. Repeat this command after reconnecting the USB cable or restarting
   ADB. Both the PC and phone then use `http://127.0.0.1:8080` as the issuer.
   Alternatively, set `KEYCLOAK_BIND_IP` to the PC's Wi-Fi IPv4 address and
   `KEYCLOAK_BASE_URL` to `http://<that-ip>:8080` when the phone can reach
   that address on the local network. This is development HTTP only.
3. Run `docker compose up -d`.
4. Open `http://127.0.0.1:8080` on this PC. Keycloak may take a short time
   to start. Sign in to the administration console with the local credentials.
5. The realm's discovery URL is `<KEYCLOAK_BASE_URL>/realms/pulsepak-dev/.well-known/openid-configuration`.
   The Android client uses Authorization Code with S256 PKCE and exact redirect
   URI `pk.pulsepak.mobile:/oauth2redirect`.

The issuer is fixed to `KEYCLOAK_BASE_URL/realms/pulsepak-dev`. Use that
same value in Android and FastAPI. With USB reverse, requests to the phone's
`127.0.0.1:8080` are forwarded to the PC. Without it, `127.0.0.1` on the
phone means only the phone. If the PC's Wi-Fi address changes in the network
option, update the local `.env` and restart Keycloak before further integration.
Self-registration is enabled for local testing. Email verification is disabled
until an email service is configured; do not use this development setting for
real patient accounts. Do not use real patient data in this development setup.

Keycloak imports this file only when `pulsepak-dev` does not already exist.
Editing the JSON later will not silently change an existing realm. The current
container uses a named development volume to retain the realm across restarts.
