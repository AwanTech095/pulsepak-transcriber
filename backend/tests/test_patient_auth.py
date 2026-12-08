"""Firebase ID token verification with synthetic keys and a mock certificate
endpoint; no network and no real Firebase project."""

import base64
import datetime
import hashlib
import hmac
import json
import time

import httpx
import jwt
import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from main_app import auth
from main_app.auth import (Account, AuthConfigurationError, FirebaseKeySource, InvalidToken,
                           TokenVerifier, account_dependency, verifier_from_settings)

PROJECT_ID = "pulsepak-demo-test"
ISSUER = "https://securetoken.google.com/" + PROJECT_ID


def new_key():
    return rsa.generate_private_key(public_exponent=65537, key_size=2048)


def certificate_pem(private_key):
    """Self-signed certificate wrapping the public key, like Google's x509 endpoint."""
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "securetoken.test")])
    now = datetime.datetime.now(datetime.timezone.utc)
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name)
            .public_key(private_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=1))
            .sign(private_key, hashes.SHA256()))
    return cert.public_bytes(serialization.Encoding.PEM).decode()


class FakeGoogleCerts:
    """Serves {kid: certificate PEM} like Google's securetoken endpoint and counts requests."""

    def __init__(self, certs, cache_control="public, max-age=3600"):
        self.certs = certs
        self.cache_control = cache_control
        self.requests = []
        self.down = False

    def handler(self, request):
        self.requests.append(str(request.url))
        if self.down:
            return httpx.Response(503)
        if str(request.url) != auth.FIREBASE_CERTS_URL:
            return httpx.Response(404)
        headers = {"Cache-Control": self.cache_control} if self.cache_control else {}
        return httpx.Response(200, json=self.certs, headers=headers)

    @property
    def transport(self):
        return httpx.MockTransport(self.handler)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


KEY = new_key()
OTHER_KEY = new_key()
KEY_CERT = certificate_pem(KEY)
OTHER_CERT = certificate_pem(OTHER_KEY)


def token(key=KEY, kid="k1", algorithm="RS256", **overrides):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": PROJECT_ID, "sub": "firebase-user-a", "iat": now,
              "exp": now + 300, "auth_time": now - 60, "user_id": "firebase-user-a",
              "firebase": {"sign_in_provider": "password"}}
    claims.update(overrides)
    claims = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(claims, key, algorithm=algorithm, headers={"kid": kid})


@pytest.fixture
def google():
    return FakeGoogleCerts({"k1": KEY_CERT})


@pytest.fixture
def verifier(google):
    return TokenVerifier(PROJECT_ID, FirebaseKeySource(google.transport))


def client_for(verifier):
    app = FastAPI()

    @app.get("/protected")
    def protected(account: Account = Depends(account_dependency(verifier))):
        return {"sub": account.sub}

    return TestClient(app)


def test_valid_token_returns_firebase_sub(verifier):
    assert verifier.verify(token()) == Account(sub="firebase-user-a")


@pytest.mark.parametrize("bad", [
    pytest.param(lambda: token(key=OTHER_KEY), id="invalid-signature"),
    pytest.param(lambda: token(exp=int(time.time()) - 120, iat=int(time.time()) - 600), id="expired"),
    pytest.param(lambda: token(iss="https://securetoken.google.com/other-project"), id="wrong-issuer"),
    pytest.param(lambda: token(iss="https://accounts.google.com"), id="google-issuer"),
    pytest.param(lambda: token(aud="other-project"), id="wrong-audience"),
    pytest.param(lambda: token(aud=[PROJECT_ID, "other-project"]), id="multi-audience"),
    pytest.param(lambda: token(aud=None), id="no-audience"),
    pytest.param(lambda: token(sub=None), id="no-sub"),
    pytest.param(lambda: token(sub="  "), id="blank-sub"),
    pytest.param(lambda: token(sub="x" * 129), id="overlong-sub"),
    pytest.param(lambda: token(exp=None), id="no-expiry"),
    pytest.param(lambda: token(iat=None), id="no-issued-at"),
    pytest.param(lambda: token(iat=int(time.time()) + 600), id="issued-in-future"),
    pytest.param(lambda: token(auth_time=None), id="no-auth-time"),
    pytest.param(lambda: token(auth_time=int(time.time()) + 600), id="auth-time-in-future"),
    pytest.param(lambda: token(auth_time="yesterday"), id="auth-time-not-number"),
    pytest.param(lambda: token(kid="unknown"), id="unknown-key-id"),
    pytest.param(lambda: "not-a-jwt", id="malformed"),
    pytest.param(lambda: token().rsplit(".", 1)[0] + ".", id="signature-stripped"),
])
def test_unacceptable_tokens_are_rejected(verifier, bad):
    with pytest.raises(InvalidToken):
        verifier.verify(bad())


def b64(data: bytes):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def test_unsigned_and_shared_secret_algorithms_are_rejected(verifier):
    now = int(time.time())
    claims = {"iss": ISSUER, "aud": PROJECT_ID, "sub": "firebase-user-a", "iat": now,
              "exp": now + 300, "auth_time": now}
    unsigned = jwt.encode(claims, None, algorithm="none", headers={"kid": "k1"})
    # Key-confusion attack: HMAC-"signed" using the public key's PEM as the secret.
    pem = KEY.public_key().public_bytes(serialization.Encoding.PEM,
                                        serialization.PublicFormat.SubjectPublicKeyInfo)
    signing_input = b64(json.dumps({"alg": "HS256", "typ": "JWT", "kid": "k1"}).encode()) + "." + \
        b64(json.dumps(claims).encode())
    signature = hmac.new(pem, signing_input.encode(), hashlib.sha256).digest()
    confused = signing_input + "." + b64(signature)
    for bad in (unsigned, confused):
        with pytest.raises(InvalidToken):
            verifier.verify(bad)


def test_non_rsa_or_unparseable_certificates_are_ignored():
    ec_key = ec.generate_private_key(ec.SECP256R1())
    google = FakeGoogleCerts({"k1": certificate_pem(ec_key), "k2": "not a certificate"})
    verifier = TokenVerifier(PROJECT_ID, FirebaseKeySource(google.transport))
    for kid in ("k1", "k2"):
        with pytest.raises(InvalidToken):
            verifier.verify(token(kid=kid))


def test_keys_follow_cache_control_and_rotation_refresh_is_rate_limited():
    google = FakeGoogleCerts({"k1": KEY_CERT}, cache_control="public, max-age=600")
    clock = Clock()
    verifier = TokenVerifier(PROJECT_ID, FirebaseKeySource(google.transport, clock))
    verifier.verify(token())
    verifier.verify(token())
    assert len(google.requests) == 1  # cached

    google.certs = {"k1": KEY_CERT, "k2": OTHER_CERT}
    with pytest.raises(InvalidToken):  # rotated key seen too soon after last fetch
        verifier.verify(token(key=OTHER_KEY, kid="k2"))
    assert len(google.requests) == 1
    clock.now += auth.MIN_REFRESH_INTERVAL_SECONDS
    assert verifier.verify(token(key=OTHER_KEY, kid="k2")).sub == "firebase-user-a"
    assert len(google.requests) == 2
    for _ in range(5):  # forged kids cannot force repeated fetches
        with pytest.raises(InvalidToken):
            verifier.verify(token(kid="forged"))
    assert len(google.requests) == 2

    clock.now += 599
    verifier.verify(token())
    assert len(google.requests) == 2  # still inside max-age
    clock.now += 1
    verifier.verify(token())
    assert len(google.requests) == 3  # max-age elapsed


@pytest.mark.parametrize("header, expected", [
    ("public, max-age=19000, must-revalidate", 19000),
    ("public, max-age=999999", auth.MAX_KEY_CACHE_SECONDS),
    ("public, max-age=1", auth.MIN_REFRESH_INTERVAL_SECONDS),
    ("no-store", auth.DEFAULT_KEY_CACHE_SECONDS),
    ("", auth.DEFAULT_KEY_CACHE_SECONDS),
])
def test_cache_lifetime_parsing(header, expected):
    assert auth.cache_seconds(header) == expected


def test_route_requires_bearer_token(verifier):
    with client_for(verifier) as client:
        missing = client.get("/protected")
        assert missing.status_code == 401
        assert missing.headers["WWW-Authenticate"] == "Bearer"
        assert client.get("/protected", headers={"Authorization": "Basic abc"}).status_code == 401
        assert client.get("/protected", headers={"Authorization": "Bearer "}).status_code == 401
        good = client.get("/protected", headers={"Authorization": f"Bearer {token()}"})
        assert good.status_code == 200 and good.json() == {"sub": "firebase-user-a"}


@pytest.mark.parametrize("bad", [
    lambda: token(key=OTHER_KEY), lambda: token(exp=int(time.time()) - 120),
    lambda: token(iss="https://securetoken.google.com/x-project"), lambda: token(aud="other-project"),
    lambda: "garbage",
])
def test_route_rejects_invalid_tokens_without_echoing_them(verifier, bad):
    value = bad()
    with client_for(verifier) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {value}"})
    assert response.status_code == 401
    assert value not in response.text
    assert set(response.json()) == {"detail"}


def test_unreachable_key_endpoint_is_503_not_401(google, verifier):
    google.down = True
    with client_for(verifier) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {token()}"})
    assert response.status_code == 503


def test_missing_or_malformed_configuration_fails_closed(tmp_path, monkeypatch):
    monkeypatch.delenv(auth.PROJECT_ID_SETTING, raising=False)
    assert verifier_from_settings(tmp_path / ".env") is None
    monkeypatch.setenv(auth.PROJECT_ID_SETTING, "Bad Project/ID")
    assert verifier_from_settings(tmp_path / ".env") is None
    with client_for(None) as client:
        response = client.get("/protected", headers={"Authorization": f"Bearer {token()}"})
    assert response.status_code == 503
    for bad in ("", "x", "UPPER-case-id", "pulsepak/../evil"):
        with pytest.raises(AuthConfigurationError):
            TokenVerifier(bad, None)


def test_settings_load_from_env_file_and_environment_has_priority(tmp_path, monkeypatch, google):
    monkeypatch.delenv(auth.PROJECT_ID_SETTING, raising=False)
    path = tmp_path / ".env"
    path.write_text("PULSEPAK_FIREBASE_PROJECT_ID=other-project\n", encoding="utf-8")
    assert verifier_from_settings(path, google.transport).project_id == "other-project"
    monkeypatch.setenv(auth.PROJECT_ID_SETTING, PROJECT_ID)
    verifier = verifier_from_settings(path, google.transport)
    assert verifier.project_id == PROJECT_ID and verifier.issuer == ISSUER
    assert verifier.verify(token()).sub == "firebase-user-a"
