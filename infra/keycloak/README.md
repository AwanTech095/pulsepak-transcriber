# PulsePak Keycloak: local development

This local server imports the `pulsepak-dev` realm and the public
`pulsepak-android` client on first start. Android sign-in and FastAPI token
checks are separate later steps.

1. Start Docker Desktop and wait until `docker info` returns a server version.
2. In this folder, copy `.env.example` to `.env` and replace the password.
   The repository ignores `.env`; do not commit credentials.
3. Run `docker compose up -d`.
4. Open `http://127.0.0.1:8080` on this PC. Keycloak may take a short time
   to start. Sign in to the administration console with the local credentials.
5. The realm's discovery URL is
   `http://127.0.0.1:8080/realms/pulsepak-dev/.well-known/openid-configuration`.
   The Android client uses Authorization Code with S256 PKCE and exact redirect
   URI `pk.pulsepak.mobile:/oauth2redirect`.

This development server is bound to the PC only. We will arrange a consistent
network address for the phone and backend before connecting either client.
Self-registration is enabled for local testing. Email verification is disabled
until an email service is configured; do not use this development setting for
real patient accounts. Do not use real patient data in this development setup.

Keycloak imports this file only when `pulsepak-dev` does not already exist.
Editing the JSON later will not silently change an existing realm. The current
container uses a named development volume to retain the realm across restarts.
