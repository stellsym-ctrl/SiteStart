"""Owner-only sign-in and server-side sessions (ADR-030), with a fake Google."""

from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
import sqlalchemy as sa

from fakes import FakeGoogle
from sitestart.core import clock
from sitestart.core.config import Config, MissingSetting
from sitestart.core.models import sessions
from sitestart.dashboard import auth
from sitestart.integrations import google_signin

REDIRECT = "http://localhost:8080/auth/callback"
CONFIG = Config(
    owner_email="Owner@Example.com",
    google_client_id=FakeGoogle.CLIENT_ID,
    google_client_secret="the-client-secret",
    session_secret="s" * 48,
)
NOW = clock.at(clock.now().date(), 9)


@pytest.fixture(autouse=True)
def empty_key_cache():
    google_signin._keys.clear()


def sign_in(engine, google, *, now=NOW, config=CONFIG, state=None, cookie=None):
    """The whole flow: start, Google's redirect back, finish. Returns the session id."""
    start = auth.start_sign_in(REDIRECT, config=config, now=now)
    params = {k: v[0] for k, v in parse_qs(urlsplit(start.url).query).items()}
    google.nonce = params["nonce"]
    return auth.finish_sign_in(
        "the-code",
        state or params["state"],
        start.cookie if cookie is None else cookie,
        REDIRECT,
        engine=engine,
        config=config,
        now=now,
        client=google.client(),
    )


def signed_in(engine, session_id, now=NOW):
    return auth.signed_in(session_id, engine=engine, config=CONFIG, now=now)


def stored_sessions(engine):
    with engine.connect() as conn:
        return conn.execute(sa.select(sessions)).all()


def test_the_owner_signs_in_and_out(committing_engine):
    session_id = sign_in(committing_engine, FakeGoogle(email="owner@example.com"))
    assert signed_in(committing_engine, session_id)

    auth.sign_out(session_id, engine=committing_engine, config=CONFIG, now=NOW)
    assert not signed_in(committing_engine, session_id)
    assert stored_sessions(committing_engine)[0].revoked_at is not None


def test_the_owner_email_is_compared_in_lowercase(committing_engine):
    assert sign_in(committing_engine, FakeGoogle(email="OWNER@example.com"))


def test_any_other_account_is_refused_and_nothing_is_stored(committing_engine):
    with pytest.raises(auth.SignInRefused, match="This account doesn't have access."):
        sign_in(committing_engine, FakeGoogle(email="someone@example.com"))
    assert stored_sessions(committing_engine) == []


def test_a_session_lasts_12_hours(committing_engine):
    session_id = sign_in(committing_engine, FakeGoogle())
    assert signed_in(committing_engine, session_id, NOW + timedelta(hours=11, minutes=59))
    assert not signed_in(committing_engine, session_id, NOW + timedelta(hours=12))


def test_only_a_keyed_hash_of_the_session_id_is_stored(committing_engine):
    session_id = sign_in(committing_engine, FakeGoogle())
    (row,) = stored_sessions(committing_engine)
    assert session_id not in row.id_hash
    assert set(row._mapping) == {"id_hash", "created_at", "expires_at", "revoked_at"}  # no email
    other_secret = Config(**{**CONFIG.__dict__, "session_secret": "t" * 48})
    assert not auth.signed_in(session_id, engine=committing_engine, config=other_secret, now=NOW)


@pytest.mark.parametrize("session_id", [None, "", "made-up-session-id"])
def test_no_or_unknown_session_isnt_signed_in(committing_engine, session_id):
    assert not signed_in(committing_engine, session_id)


def test_signing_out_without_a_session_does_nothing(committing_engine):
    auth.sign_out(None, engine=committing_engine, config=CONFIG, now=NOW)
    auth.sign_out("made-up", engine=committing_engine, config=CONFIG, now=NOW)


# --- a sign-in that can't be trusted ----------------------------------------------------------


def test_a_changed_state_is_refused(committing_engine):
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(), state="someone-elses-state")


@pytest.mark.parametrize("cookie", ["", "no-dot", "tampered.signature"])
def test_a_missing_or_altered_sign_in_cookie_is_refused(committing_engine, cookie):
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(), cookie=cookie)


def test_a_cookie_with_altered_contents_is_refused(committing_engine):
    start = auth.start_sign_in(REDIRECT, config=CONFIG, now=NOW)
    body, signature = start.cookie.split(".")
    altered = body[:-2] + ("AA" if body[-2:] != "AA" else "BB")
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(), cookie=f"{altered}.{signature}")


def test_a_sign_in_left_more_than_10_minutes_is_refused(committing_engine):
    start = auth.start_sign_in(REDIRECT, config=CONFIG, now=NOW - timedelta(minutes=11))
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(), cookie=start.cookie)


def test_a_bad_token_from_google_fails_the_sign_in(committing_engine):
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(email_verified=False))
    assert stored_sessions(committing_engine) == []


def test_google_being_down_fails_the_sign_in(committing_engine):
    with pytest.raises(auth.SignInFailed):
        sign_in(committing_engine, FakeGoogle(token_status=503))


# --- settings and cookies ------------------------------------------------------------------------


def test_a_short_session_secret_is_refused():
    with pytest.raises(ValueError, match="at least 32"):
        auth.start_sign_in(REDIRECT, config=Config(**{**CONFIG.__dict__, "session_secret": "x"}))


def test_missing_settings_are_named():
    with pytest.raises(MissingSetting, match="SESSION_SECRET"):
        auth.start_sign_in(REDIRECT, config=Config(google_client_id="id"))


def test_cookies_are_secure_http_only_and_same_site_lax():
    assert auth.COOKIE_OPTIONS == {"secure": True, "httponly": True, "samesite": "lax", "path": "/"}
