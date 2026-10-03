"""The Google sign-in client, against a fake Google that signs tokens with a test key."""

from urllib.parse import parse_qs, urlsplit

import httpx2
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

from fakes import FakeGoogle
from sitestart.integrations import google_signin
from sitestart.integrations.google_signin import GoogleSignInError, GoogleUnavailable

CLIENT_ID = FakeGoogle.CLIENT_ID


@pytest.fixture(autouse=True)
def empty_key_cache():
    google_signin._keys.clear()
    yield
    google_signin._keys.clear()


def verify(google, token=None, nonce="test-nonce"):
    return google_signin.verify_id_token(token or google.mint(), CLIENT_ID, nonce, google.client())


# --- the sign-in page --------------------------------------------------------------------------


def test_the_sign_in_page_asks_only_for_the_email_with_pkce():
    url = google_signin.authorization_url(
        CLIENT_ID, "http://localhost:8080/auth/callback", "the-state", "the-nonce", "challenge"
    )
    params = {name: values[0] for name, values in parse_qs(urlsplit(url).query).items()}
    assert url.startswith(google_signin.AUTHORIZE_URL)
    assert params["scope"] == "openid email"  # never profile, so no name is sent
    assert params["response_type"] == "code"
    assert (params["code_challenge"], params["code_challenge_method"]) == ("challenge", "S256")
    assert (params["state"], params["nonce"]) == ("the-state", "the-nonce")
    assert params["redirect_uri"] == "http://localhost:8080/auth/callback"


# --- trading the code --------------------------------------------------------------------------


def test_the_code_is_traded_for_the_id_token():
    google = FakeGoogle()
    token = google_signin.exchange_code(
        "the-code", "http://localhost/cb", "the-verifier", CLIENT_ID, "the-secret", google.client()
    )
    assert verify(google, token) == "owner@example.com"
    sent = parse_qs(google.requests_to(google_signin.TOKEN_URL)[0].content.decode())
    assert sent["code"] == ["the-code"]
    assert sent["code_verifier"] == ["the-verifier"]
    assert sent["client_secret"] == ["the-secret"]


def test_a_refused_code_is_a_sign_in_error():
    google = FakeGoogle(token_status=400)
    with pytest.raises(GoogleSignInError, match="refused"):
        google_signin.exchange_code("c", "r", "v", CLIENT_ID, "s", google.client())


@pytest.mark.parametrize("failure", [httpx2.Response(503), httpx2.ConnectError("down")])
def test_google_being_down_is_unavailable(failure):
    def down(request):
        if isinstance(failure, Exception):
            raise failure
        return failure

    client = httpx2.Client(transport=httpx2.MockTransport(down))
    with pytest.raises(GoogleUnavailable):
        google_signin.exchange_code("c", "r", "v", CLIENT_ID, "s", client)


# --- checking the token ------------------------------------------------------------------------


def test_a_good_token_gives_the_email_in_lowercase():
    assert verify(FakeGoogle(email="Owner@Example.com")) == "owner@example.com"


@pytest.mark.parametrize(
    ("claims", "reason"),
    [
        ({"aud": "someone-elses-client"}, "Audience"),
        ({"iss": "https://evil.example.com"}, "issuer"),
        ({"exp": 1_000_000_000}, "expired"),
        ({"email_verified": False}, "verified"),
        ({"email_verified": "true"}, "verified"),  # must be the JSON true, not a string
        ({"email_verified": None}, "verified"),
        ({"email": None}, "email"),
        ({"nonce": None}, "nonce"),
        ({"nonce": "another-sign-in"}, "different sign-in"),
    ],
)
def test_a_token_failing_any_check_is_refused(claims, reason):
    google = FakeGoogle()
    with pytest.raises(GoogleSignInError, match=reason):
        verify(google, google.mint(**claims))


def test_a_token_signed_by_another_key_is_refused():
    google = FakeGoogle()
    other_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    with pytest.raises(GoogleSignInError, match="Signature"):
        verify(google, google.mint(key=other_key))


def test_a_token_using_a_shared_secret_algorithm_is_refused():
    google = FakeGoogle()
    forged = google.mint(key="a-guessable-secret-that-is-32-bytes!", algorithm="HS256")
    with pytest.raises(GoogleSignInError):
        verify(google, forged)


def test_a_key_id_google_doesnt_list_is_refused():
    google = FakeGoogle()
    with pytest.raises(GoogleSignInError, match="key Google doesn't list"):
        verify(google, google.mint(key_id="unknown-key"))


def test_googles_keys_are_fetched_once_and_kept():
    google = FakeGoogle()
    verify(google)
    verify(google)
    assert len(google.requests_to(google_signin.KEYS_URL)) == 1


def test_unknown_key_ids_dont_refetch_the_keys_on_every_request():
    google = FakeGoogle()
    verify(google)
    for _ in range(3):
        with pytest.raises(GoogleSignInError):
            verify(google, google.mint(key_id="unknown-key"))
    assert len(google.requests_to(google_signin.KEYS_URL)) == 1


def test_keys_unavailable_is_unavailable():
    with pytest.raises(GoogleUnavailable):
        verify(FakeGoogle(keys_status=503))


@pytest.mark.parametrize(
    ("header", "seconds"),
    [("public, max-age=21600, must-revalidate", 21600), ("no-cache", 3600), ("", 3600)],
)
def test_keys_are_kept_as_long_as_google_says(header, seconds):
    assert google_signin._max_age(header) == seconds
