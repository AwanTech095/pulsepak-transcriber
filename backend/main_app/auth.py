"""Verify Firebase Authentication ID tokens for patient-facing routes.

Follows Firebase's "Verify ID tokens using a third-party JWT library" rules:
RS256 only, `kid` must name one of Google's published securetoken certificates,
`exp` in the future, `iat` and `auth_time` in the past, `aud` equal to the
configured project ID, `iss` equal to https://securetoken.google.com/<project-id>
and a nonempty `sub` (the immutable Firebase user ID).

Fail closed: without a configured project ID every protected request is refused.
Tokens, keys and claims are never logged or echoed in errors.
"""

import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path

import httpx
import jwt
from cryptography import x509
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import HTTPException, Request

from .config import ENV_FILE, load_setting

PROJECT_ID_SETTING = "PULSEPAK_FIREBASE_PROJECT_ID"
FIREBASE_CERTS_URL = ("https://www.googleapis.com/robot/v1/metadata/x509/"
                      "securetoken@system.gserviceaccount.com")
ISSUER_PREFIX = "https://securetoken.google.com/"
ALLOWED_ALGORITHMS = ("RS256",)  # Never "none" or shared-secret HS*.
CLOCK_LEEWAY_SECONDS = 30
DEFAULT_KEY_CACHE_SECONDS = 300  # Used when Google's response has no Cache-Control max-age.
MAX_KEY_CACHE_SECONDS = 6 * 3600
MIN_REFRESH_INTERVAL_SECONDS = 30
MAX_SUB_LENGTH = 128  # Firebase user IDs are at most 128 characters.
PROJECT_ID_PATTERN = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]")


class AuthConfigurationError(Exception):
    """The server cannot verify tokens: missing settings or unavailable signing keys."""


class InvalidToken(Exception):
    """The presented token is absent, malformed, unverifiable or not acceptable."""


@dataclass(frozen=True)
class Account:
    """A verified caller. `sub` is the immutable Firebase user ID."""

    sub: str


def cache_seconds(cache_control: str) -> int:
    match = re.search(r"max-age=(\d+)", cache_control or "")
    if not match:
        return DEFAULT_KEY_CACHE_SECONDS
    return max(MIN_REFRESH_INTERVAL_SECONDS, min(int(match.group(1)), MAX_KEY_CACHE_SECONDS))


class FirebaseKeySource:
    """Fetch Google's securetoken certificates and cache their public keys by `kid`.

    Keys refresh when the response's Cache-Control max-age expires, or early when
    an unknown kid appears (key rotation), but not more often than
    MIN_REFRESH_INTERVAL_SECONDS so forged kids cannot make the backend hammer Google.
    """

    def __init__(self, transport=None, clock=time.monotonic, url=FIREBASE_CERTS_URL):
        self.transport = transport
        self.clock = clock
        self.url = url
        self.lock = threading.Lock()
        self.keys = {}
        self.fetched_at = None
        self.max_age = DEFAULT_KEY_CACHE_SECONDS

    def _fetch(self):
        try:
            with httpx.Client(transport=self.transport, timeout=10, follow_redirects=False) as client:
                response = client.get(self.url)
                response.raise_for_status()
                document = response.json()
        except (httpx.HTTPError, ValueError):
            raise AuthConfigurationError("Sign-in signing keys are unavailable.") from None
        if not isinstance(document, dict):
            raise AuthConfigurationError("Sign-in signing keys are malformed.")
        keys = {}
        for kid, pem in document.items():
            if not isinstance(kid, str) or not isinstance(pem, str):
                continue
            try:
                public_key = x509.load_pem_x509_certificate(pem.encode()).public_key()
            except ValueError:
                continue
            if isinstance(public_key, rsa.RSAPublicKey):
                keys[kid] = public_key
        return keys, cache_seconds(response.headers.get("Cache-Control", ""))

    def get(self, kid: str):
        with self.lock:
            now = self.clock()
            stale = self.fetched_at is None or now - self.fetched_at >= self.max_age
            may_refresh = self.fetched_at is None or now - self.fetched_at >= MIN_REFRESH_INTERVAL_SECONDS
            if stale or (kid not in self.keys and may_refresh):
                self.keys, self.max_age = self._fetch()
                self.fetched_at = now
            key = self.keys.get(kid)
        if key is None:
            raise InvalidToken()
        return key


def valid_project_id(project_id) -> bool:
    return isinstance(project_id, str) and PROJECT_ID_PATTERN.fullmatch(project_id) is not None


class TokenVerifier:
    def __init__(self, project_id: str, key_source, wall_clock=time.time):
        if not valid_project_id(project_id):
            raise AuthConfigurationError("A valid Firebase project ID is required.")
        self.project_id = project_id
        self.issuer = ISSUER_PREFIX + project_id
        self.key_source = key_source
        self.wall_clock = wall_clock

    def verify(self, token: str) -> Account:
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError:
            raise InvalidToken() from None
        kid = header.get("kid")
        if header.get("alg") not in ALLOWED_ALGORITHMS or not isinstance(kid, str):
            raise InvalidToken()
        key = self.key_source.get(kid)
        try:
            claims = jwt.decode(
                token, key, algorithms=list(ALLOWED_ALGORITHMS), audience=self.project_id,
                issuer=self.issuer, leeway=CLOCK_LEEWAY_SECONDS,
                options={"require": ["exp", "iat", "iss", "aud", "sub", "auth_time"]},
            )
        except jwt.PyJWTError:
            raise InvalidToken() from None
        # Firebase issues a single-string audience; refuse multi-audience tokens.
        if claims.get("aud") != self.project_id:
            raise InvalidToken()
        auth_time = claims.get("auth_time")
        if (not isinstance(auth_time, (int, float)) or isinstance(auth_time, bool)
                or auth_time > self.wall_clock() + CLOCK_LEEWAY_SECONDS):
            raise InvalidToken()
        sub = claims.get("sub")
        if not isinstance(sub, str) or not sub.strip() or len(sub) > MAX_SUB_LENGTH:
            raise InvalidToken()
        return Account(sub=sub)


def verifier_from_settings(path: Path = ENV_FILE, transport=None):
    """Build the production verifier, or None when the project ID is absent or
    malformed (routes then refuse with 503)."""
    project_id = load_setting(PROJECT_ID_SETTING, path)
    if not valid_project_id(project_id):
        return None
    return TokenVerifier(project_id, FirebaseKeySource(transport))


def account_dependency(verifier):
    """FastAPI dependency returning the verified Account. Declare it as a sync def
    so FastAPI fetches signing keys in its threadpool rather than the event loop."""
    unauthorized = {"WWW-Authenticate": "Bearer"}

    def require_account(request: Request) -> Account:
        if verifier is None:
            raise HTTPException(503, "Patient sign-in is not configured on this server.")
        scheme, _, token = request.headers.get("Authorization", "").partition(" ")
        if scheme.lower() != "bearer" or not token.strip():
            raise HTTPException(401, "Sign in to continue.", headers=unauthorized)
        try:
            return verifier.verify(token.strip())
        except InvalidToken:
            raise HTTPException(401, "Your sign-in is invalid or has expired. Sign in again.",
                                headers=unauthorized) from None
        except AuthConfigurationError:
            raise HTTPException(503, "Sign-in service is unavailable. Try again later.") from None

    return require_account
