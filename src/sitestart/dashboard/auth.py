"""Owner-only Google sign-in and server-side sessions for the dashboard (ADR-030).

The dashboard framework adds the routes and sets the cookies; everything else is here:

    start = start_sign_in(redirect_uri)
        # set start.cookie as STATE_COOKIE (10 minutes), then redirect the browser to start.url
    session_id = finish_sign_in(code, state, state_cookie, redirect_uri)
        # on /auth/callback; set session_id as SESSION_COOKIE (12 hours) and clear STATE_COOKIE
    signed_in(session_id)
        # on every request: only a live session gets in
    sign_out(session_id)
        # then clear SESSION_COOKIE

Both cookies use COOKIE_OPTIONS. Any account but OWNER_EMAIL gets SignInRefused, whose message
is the one to show, and nothing about it is stored or logged.
"""

import base64
import hashlib
import hmac
import json
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2
from sqlalchemy.engine import Engine

from sitestart.core import clock
from sitestart.core.config import Config, get_config
from sitestart.core.database import transaction
from sitestart.dashboard import repository
from sitestart.integrations import google_signin

SESSION_COOKIE = "sitestart_session"
STATE_COOKIE = "sitestart_sign_in"
COOKIE_OPTIONS = {"secure": True, "httponly": True, "samesite": "lax", "path": "/"}
SESSION_LENGTH = timedelta(hours=12)
SIGN_IN_WINDOW = timedelta(minutes=10)
MIN_SECRET_LENGTH = 32

NO_ACCESS = "This account doesn't have access."
TRY_AGAIN = "Sign-in didn't finish. Please try again."


class SignInRefused(Exception):
    """A Google account other than the owner's. Show its message; store nothing."""

    def __init__(self) -> None:
        super().__init__(NO_ACCESS)


class SignInFailed(Exception):
    """The sign-in expired, was tampered with, or Google couldn't finish it. Start again."""


@dataclass(frozen=True)
class SignInStart:
    url: str  # Google's sign-in page for this attempt
    cookie: str  # the signed state, nonce and PKCE verifier, for STATE_COOKIE


def start_sign_in(
    redirect_uri: str, *, config: Config | None = None, now: datetime | None = None
) -> SignInStart:
    config = config or get_config()
    now = now or clock.now()
    state, nonce, verifier = (secrets.token_urlsafe(32) for _ in range(3))
    challenge = _b64(hashlib.sha256(verifier.encode()).digest())
    attempt = {
        "state": state,
        "nonce": nonce,
        "verifier": verifier,
        "expires": (now + SIGN_IN_WINDOW).timestamp(),
    }
    url = google_signin.authorization_url(
        config.require("google_client_id"), redirect_uri, state, nonce, challenge
    )
    return SignInStart(url=url, cookie=_sign(attempt, _secret(config)))


def finish_sign_in(
    code: str,
    state: str,
    state_cookie: str | None,
    redirect_uri: str,
    *,
    engine: Engine | None = None,
    config: Config | None = None,
    now: datetime | None = None,
    client: httpx2.Client | None = None,
) -> str:
    """Checks Google's answer and starts a session for the owner. Returns the new session id."""
    config = config or get_config()
    now = now or clock.now()
    secret = _secret(config)
    owner = config.require("owner_email").strip().lower()
    client_id = config.require("google_client_id")

    attempt = _unsign(state_cookie, secret)
    if attempt is None or attempt["expires"] < now.timestamp():
        raise SignInFailed(TRY_AGAIN)
    if not hmac.compare_digest(state, attempt["state"]):
        raise SignInFailed(TRY_AGAIN)
    try:
        token = google_signin.exchange_code(
            code,
            redirect_uri,
            attempt["verifier"],
            client_id,
            config.require("google_client_secret"),
            client,
        )
        email = google_signin.verify_id_token(token, client_id, attempt["nonce"], client)
    except google_signin.GoogleSignInError as error:
        raise SignInFailed(TRY_AGAIN) from error
    if not hmac.compare_digest(email.encode(), owner.encode()):
        raise SignInRefused()

    session_id = secrets.token_urlsafe(32)
    with transaction(engine) as conn:
        repository.create_session(conn, _hash(session_id, secret), now, now + SESSION_LENGTH)
    return session_id


def signed_in(
    session_id: str | None,
    *,
    engine: Engine | None = None,
    config: Config | None = None,
    now: datetime | None = None,
) -> bool:
    if not session_id:
        return False
    secret = _secret(config or get_config())
    with transaction(engine) as conn:
        return repository.is_live(conn, _hash(session_id, secret), now or clock.now())


def sign_out(
    session_id: str | None,
    *,
    engine: Engine | None = None,
    config: Config | None = None,
    now: datetime | None = None,
) -> None:
    if not session_id:
        return
    secret = _secret(config or get_config())
    with transaction(engine) as conn:
        repository.revoke_session(conn, _hash(session_id, secret), now or clock.now())


def _secret(config: Config) -> bytes:
    secret = config.require("session_secret")
    if len(secret) < MIN_SECRET_LENGTH:
        raise ValueError(
            f"SESSION_SECRET must be at least {MIN_SECRET_LENGTH} characters. Make one with: "
            'python -c "import secrets; print(secrets.token_urlsafe(48))"'
        )
    return secret.encode()


def _hash(session_id: str, secret: bytes) -> str:
    return hmac.new(secret, session_id.encode(), hashlib.sha256).hexdigest()


def _sign(data: dict, secret: bytes) -> str:
    body = _b64(json.dumps(data, separators=(",", ":")).encode())
    signature = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    return f"{body}.{signature}"


def _unsign(cookie: str | None, secret: bytes) -> dict | None:
    """The data in a cookie made by _sign, or None if it's missing, malformed or altered."""
    if not cookie or cookie.count(".") != 1:
        return None
    body, signature = cookie.split(".")
    expected = _b64(hmac.new(secret, body.encode(), hashlib.sha256).digest())
    if not hmac.compare_digest(signature, expected):
        return None
    try:
        data = json.loads(base64.urlsafe_b64decode(body + "=" * (-len(body) % 4)))
    except ValueError:
        return None
    keys = {"state", "nonce", "verifier", "expires"}
    return data if isinstance(data, dict) and keys <= data.keys() else None


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()
