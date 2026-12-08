# PulsePak Keycloak: local development

This is the first infrastructure step only: start a local Keycloak server.
The realm, clients, Android sign-in and FastAPI token checks come later.

1. Start Docker Desktop and wait until `docker info` returns a server version.
2. In this folder, copy `.env.example` to `.env` and replace the password.
   The repository ignores `.env`; do not commit credentials.
3. Run `docker compose up -d`.
4. Open `http://127.0.0.1:8080` on this PC. Keycloak may take a short time
   to start. Sign in to the administration console with the local credentials.

This development server is bound to the PC only. We will arrange a consistent
network address for the phone and backend before connecting either client.
Do not use real patient data in this development setup.
