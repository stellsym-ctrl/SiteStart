"""Saved samples and fake outside services, shared by tests across features.

Import with `from fakes import ...` (pytest puts tests/ on the import path).
"""

import json
import re
import time
import uuid
from pathlib import Path

import anthropic
import httpx2
import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

from sitestart.integrations import cslb, datasf, google_signin

FIXTURES = Path(__file__).resolve().parent / "fixtures"
PERMIT_ROWS = json.loads(
    (FIXTURES / "datasf" / "permits_issued_2026-09-20_to_2026-09-26.json").read_text()
)
CONTACT_ROWS = json.loads(
    (FIXTURES / "datasf" / "contacts_for_permits_issued_2026-09-20_to_2026-09-26.json").read_text()
)
CSLB_SAMPLE = FIXTURES / "cslb" / "MasterLicenseData_sample.csv"


def sample_permits() -> list[datasf.PermitRow]:
    """The 329 permit rows issued Sep 20-26, 2026, parsed as the DataSF client returns them."""
    return [datasf._permit(row) for row in PERMIT_ROWS]


def sample_contacts() -> list[datasf.ContactRow]:
    """The contractor contact rows for those permits."""
    return [datasf._contact(row) for row in CONTACT_ROWS if row["role"] == "contractor"]


def sample_licenses() -> list[cslb.LicenseRow]:
    """The 212 CSLB licenses in the saved sample."""
    return list(cslb.read_licenses(CSLB_SAMPLE))


class FakeDataSF:
    """Serves the saved samples the way DataSF would: filtered by permit number, and paged.

    Canned responses (or exceptions to raise) are used first, one per request.
    """

    def __init__(self, responses=None, missing_columns=()):
        self.requests: list[httpx2.Request] = []
        self.responses = list(responses or [])
        self.missing_columns = set(missing_columns)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.responses:
            canned = self.responses.pop(0)
            if isinstance(canned, Exception):
                raise canned
            return canned
        path, params = request.url.path, request.url.params
        for dataset, columns in datasf.COLUMNS.items():
            if path == f"/api/views/{dataset}.json":
                present = [{"fieldName": c} for c in columns if c not in self.missing_columns]
                return httpx2.Response(200, json={"columns": present})
        if path == f"/resource/{datasf.PERMITS}.json":
            rows = PERMIT_ROWS
        elif path == f"/resource/{datasf.CONTACTS}.json":
            wanted = set(re.findall(r"'([^']+)'", params["$where"].split(" in ", 1)[1]))
            rows = [
                r
                for r in CONTACT_ROWS
                if r["permit_number"] in wanted and r["role"] == "contractor"
            ]
        else:
            return httpx2.Response(404)
        offset, limit = int(params["$offset"]), int(params["$limit"])
        return httpx2.Response(200, json=rows[offset : offset + limit])

    def client(self) -> httpx2.Client:
        return datasf.make_client(transport=httpx2.MockTransport(self))

    def params(self, index: int = 0):
        return self.requests[index].url.params

    def requests_to(self, dataset: str) -> list[httpx2.Request]:
        return [r for r in self.requests if r.url.path == f"/resource/{dataset}.json"]


class FakeCSLB:
    """Serves the saved CSLB sample as the download, or canned responses / exceptions in turn."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.requests: list[httpx2.Request] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.responses:
            canned = self.responses.pop(0)
            if isinstance(canned, Exception):
                raise canned
            return canned
        return csv_response()

    def client(self) -> httpx2.Client:
        return httpx2.Client(transport=httpx2.MockTransport(self))


def csv_response(body: bytes | None = None) -> httpx2.Response:
    content = CSLB_SAMPLE.read_bytes() if body is None else body
    return httpx2.Response(200, content=content, headers={"content-type": "text/csv"})


class FakeClaude:
    """Answers like the Messages API: always the same category and summary, or an error status,
    or a refusal. Records each request body."""

    def __init__(
        self, category="Interior remodel", summary="Remodel the unit.", status=200, refuse=False
    ):
        self.category, self.summary, self.status, self.refuse = category, summary, status, refuse
        self.bodies: list[dict] = []

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.bodies.append(json.loads(request.content))
        if self.status != 200:
            error = {"type": "error", "error": {"type": "overloaded_error", "message": "busy"}}
            return httpx2.Response(self.status, json=error)
        text = json.dumps({"category": self.category, "summary": self.summary})
        return httpx2.Response(
            200,
            json={
                "id": "msg_fake",
                "type": "message",
                "role": "assistant",
                "model": "claude-haiku-4-5",
                "content": [] if self.refuse else [{"type": "text", "text": text}],
                "stop_reason": "refusal" if self.refuse else "end_turn",
                "stop_sequence": None,
                "usage": {"input_tokens": 500, "output_tokens": 20},
            },
        )

    def client(self) -> anthropic.Anthropic:
        http = anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(self))
        return anthropic.Anthropic(api_key="test-key", http_client=http, max_retries=0)


# One RSA key for every FakeGoogle (each has its own key id), so tests don't wait to make keys.
_GOOGLE_KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


class FakeGoogle:
    """Google's token endpoint and signing keys. Mints ID tokens with its own test key.

    Set `nonce` to the sign-in's nonce before the code is exchanged. Extra claims override the
    defaults; a claim set to None is left out.
    """

    CLIENT_ID = "test-client.apps.googleusercontent.com"

    def __init__(self, email="owner@example.com", token_status=200, keys_status=200, **claims):
        self.email, self.claims = email, claims
        self.token_status, self.keys_status = token_status, keys_status
        self.key_id = uuid.uuid4().hex
        self.nonce = "test-nonce"
        self.requests: list[httpx2.Request] = []

    def mint(self, key=None, key_id=None, algorithm="RS256", **overrides) -> str:
        now = int(time.time())
        claims = {
            "iss": "https://accounts.google.com",
            "aud": self.CLIENT_ID,
            "sub": "109876543210",
            "email": self.email,
            "email_verified": True,
            "iat": now,
            "exp": now + 3600,
            "nonce": self.nonce,
            **self.claims,
            **overrides,
        }
        claims = {name: value for name, value in claims.items() if value is not None}
        headers = {"kid": key_id or self.key_id}
        return jwt.encode(claims, key or _GOOGLE_KEY, algorithm=algorithm, headers=headers)

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        url = str(request.url).split("?")[0]
        if url == google_signin.KEYS_URL:
            key = RSAAlgorithm.to_jwk(_GOOGLE_KEY.public_key(), as_dict=True)
            key.update(kid=self.key_id, alg="RS256", use="sig")
            headers = {"cache-control": "public, max-age=21600, must-revalidate"}
            return httpx2.Response(self.keys_status, json={"keys": [key]}, headers=headers)
        if url == google_signin.TOKEN_URL:
            if self.token_status != 200:
                return httpx2.Response(self.token_status, json={"error": "invalid_grant"})
            return httpx2.Response(200, json={"id_token": self.mint(), "access_token": "unused"})
        return httpx2.Response(404)

    def client(self) -> httpx2.Client:
        return httpx2.Client(transport=httpx2.MockTransport(self))

    def requests_to(self, url: str) -> list[httpx2.Request]:
        return [r for r in self.requests if str(r.url).split("?")[0] == url]
