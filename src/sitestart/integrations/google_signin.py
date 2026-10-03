"""Google sign-in for the dashboard (ADR-030): OpenID Connect with PKCE, asking only for the email.

The browser goes to authorization_url(). Google sends it back with a code, which exchange_code()
trades for an ID token, and verify_id_token() checks that token and returns the account's email.
The scopes are openid and email only, so Google never sends a name.
"""

import hmac
import time
from typing import Any
from urllib.parse import urlencode

import httpx2
import jwt

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
KEYS_URL = "https://www.googleapis.com/oauth2/v3/certs"
ISSUERS = ("https://accounts.google.com", "accounts.google.com")
SCOPES = "openid email"
CLOCK_SKEW = 30  # seconds of leeway on the token's times
KEYS_REFETCH_GAP = 60  # an unknown key id refetches Google's keys at most this often (seconds)


class GoogleSignInError(RuntimeError):
    """The sign-in can't be completed or trusted; the person should start again."""


class GoogleUnavailable(GoogleSignInError):
    """Google couldn't be reached or answered with a server error; worth trying again."""


def make_client(**kwargs: Any) -> httpx2.Client:
    return httpx2.Client(timeout=15, **kwargs)


def authorization_url(
    client_id: str, redirect_uri: str, state: str, nonce: str, code_challenge: str
) -> str:
    """Google's sign-in page for this attempt. code_challenge is the S256 hash of the verifier."""
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": SCOPES,
        "state": state,
        "nonce": nonce,
        "code_challenge": code_challenge,
        "code_challenge_method": "S256",
        "prompt": "select_account",
    }
    return f"{AUTHORIZE_URL}?{urlencode(params)}"


def exchange_code(
    code: str,
    redirect_uri: str,
    code_verifier: str,
    client_id: str,
    client_secret: str,
    client: httpx2.Client | None = None,
) -> str:
    """Trades the code Google sent back for the account's ID token (a JWT, not yet checked)."""
    data = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect_uri,
        "code_verifier": code_verifier,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    response = _request(client, "POST", TOKEN_URL, data=data)
    if response.status_code != 200:
        # Google's error body names the reason (for example invalid_grant); it holds no secret.
        raise GoogleSignInError(f"Google refused the sign-in code ({response.status_code})")
    token = response.json().get("id_token")
    if not token:
        raise GoogleSignInError("Google's answer had no ID token")
    return token


def verify_id_token(
    token: str, client_id: str, nonce: str, client: httpx2.Client | None = None
) -> str:
    """Checks the token's signature, issuer, audience, expiry, nonce and verified email.

    Returns the email in lowercase. Raises GoogleSignInError if any check fails.
    """
    try:
        key_id = jwt.get_unverified_header(token).get("kid")
        claims = jwt.decode(
            token,
            _signing_key(key_id, client),
            algorithms=["RS256"],
            audience=client_id,
            issuer=ISSUERS,
            leeway=CLOCK_SKEW,
            options={"require": ["iss", "aud", "exp", "iat", "sub", "email", "nonce"]},
        )
    except jwt.PyJWTError as error:
        raise GoogleSignInError(f"The sign-in token isn't valid: {error}") from error
    if not hmac.compare_digest(str(claims["nonce"]), nonce):
        raise GoogleSignInError("The sign-in token belongs to a different sign-in")
    if claims.get("email_verified") is not True:
        raise GoogleSignInError("Google hasn't verified this account's email")
    return str(claims["email"]).lower()


class _KeyCache:
    """Google's public signing keys, by key id, refetched when they expire or a new id appears."""

    def __init__(self) -> None:
        self.clear()

    def clear(self) -> None:
        self.keys: dict[str, Any] = {}
        self.expires = 0.0
        self.fetched = 0.0

    def get(self, key_id: str | None, client: httpx2.Client | None) -> Any:
        now = time.monotonic()
        stale = now >= self.expires
        unknown = key_id not in self.keys and now - self.fetched >= KEYS_REFETCH_GAP
        if stale or unknown:
            self._fetch(client, now)
        if key_id not in self.keys:
            raise GoogleSignInError("The sign-in token was signed with a key Google doesn't list")
        return self.keys[key_id]

    def _fetch(self, client: httpx2.Client | None, now: float) -> None:
        response = _request(client, "GET", KEYS_URL)
        if response.status_code != 200:
            raise GoogleUnavailable(f"Google's signing keys returned {response.status_code}")
        key_set = jwt.PyJWKSet.from_dict(response.json())
        self.keys = {key.key_id: key.key for key in key_set.keys if key.key_id}
        self.fetched = now
        self.expires = now + _max_age(response.headers.get("cache-control", ""))


_keys = _KeyCache()


def _signing_key(key_id: str | None, client: httpx2.Client | None) -> Any:
    return _keys.get(key_id, client)


def _max_age(cache_control: str) -> int:
    """Seconds Google says its keys may be kept; an hour if it doesn't say."""
    for part in cache_control.split(","):
        name, _, value = part.strip().partition("=")
        if name == "max-age" and value.isdigit():
            return int(value)
    return 3600


def _request(client: httpx2.Client | None, method: str, url: str, **kwargs: Any) -> httpx2.Response:
    http = client or make_client()
    try:
        response = http.request(method, url, **kwargs)
    except httpx2.TransportError as error:
        raise GoogleUnavailable(f"Couldn't reach Google: {error}") from error
    finally:
        if client is None:
            http.close()
    if response.status_code >= 500:
        raise GoogleUnavailable(f"Google returned {response.status_code}")
    return response
