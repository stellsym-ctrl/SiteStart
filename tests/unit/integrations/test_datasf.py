import json
import re
from dataclasses import fields
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

import httpx2
import pytest

from sitestart.core.models import contacts, permits
from sitestart.integrations import datasf

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "datasf"
PERMIT_ROWS = json.loads((FIXTURES / "permits_issued_2026-09-20_to_2026-09-26.json").read_text())
CONTACT_ROWS = json.loads(
    (FIXTURES / "contacts_for_permits_issued_2026-09-20_to_2026-09-26.json").read_text()
)


class FakeDataSF:
    """Serves the saved samples the way DataSF would: filtered, ordered and paged."""

    def __init__(self, responses=None):
        self.requests: list[httpx2.Request] = []
        self.responses = list(responses or [])  # canned responses or errors, used first

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        if self.responses:
            canned = self.responses.pop(0)
            if isinstance(canned, Exception):
                raise canned
            return canned
        params = request.url.params
        if request.url.path == f"/resource/{datasf.PERMITS}.json":
            rows = PERMIT_ROWS
        elif request.url.path == f"/resource/{datasf.CONTACTS}.json":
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

    def params(self, index: int = 0):
        return self.requests[index].url.params


@pytest.fixture
def fake():
    return FakeDataSF()


@pytest.fixture
def client(fake):
    with datasf.make_client(transport=httpx2.MockTransport(fake)) as http:
        yield http


@pytest.fixture
def no_sleep(monkeypatch):
    delays = []
    monkeypatch.setattr(datasf.time, "sleep", delays.append)
    return delays


# --- records match the tables ----------------------------------------------------------------


def test_permit_row_fields_match_the_permits_table():
    stored = [c.name for c in permits.columns if c.name not in {"id", "pulled_at"}]
    assert [f.name for f in fields(datasf.PermitRow)] == stored


def test_contact_row_fields_match_the_contacts_table():
    stored = [c.name for c in contacts.columns if c.name not in {"id", "pulled_at"}]
    assert [f.name for f in fields(datasf.ContactRow)] == stored


# --- permits ---------------------------------------------------------------------------------


def test_fetch_permits_returns_every_row_for_the_week(client):
    rows = datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), client)
    assert len(rows) == 329
    assert len({r.permit_number for r in rows}) == 298
    assert sum(r.primary_address for r in rows) == 298


def test_permit_values_are_typed(client):
    rows = datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), client)
    row = next(r for r in rows if r.permit_number == "202608277286" and r.primary_address)
    assert row.estimated_cost == Decimal("202000.0")
    assert row.revised_cost == Decimal("202000.0")
    assert row.issued_date == datetime(2026, 9, 21, 9, 20, 12)
    assert row.status == "issued"
    assert row.neighborhood == "Financial District/South Beach"
    assert row.zipcode == "94111"
    assert row.latitude == pytest.approx(37.793040107)
    assert row.longitude == pytest.approx(-122.398031558)
    assert row.reroof is False


def test_fetch_permits_asks_for_the_week_and_only_the_columns_we_store(client, fake):
    datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), client)
    params = fake.params()
    assert fake.requests[0].url.host == "data.sf.gov"
    assert params["$where"] == (
        "issued_date >= '2026-09-20T00:00:00' AND issued_date < '2026-09-27T00:00:00'"
    )
    assert params["$select"].split(",") == list(datasf.PERMIT_COLUMNS)
    assert params["$order"] == ":id"


def test_fetch_permits_follows_pages(client, fake, monkeypatch):
    monkeypatch.setattr(datasf, "PAGE_SIZE", 100)
    rows = datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), client)
    assert len(rows) == 329
    assert [fake.params(i)["$offset"] for i in range(len(fake.requests))] == [
        "0",
        "100",
        "200",
        "300",
    ]


# --- contacts --------------------------------------------------------------------------------


def test_contacts_are_requested_in_chunks_for_contractors_only(client, fake):
    numbers = {r["permit_number"] for r in PERMIT_ROWS}
    rows = datasf.fetch_contractor_contacts(numbers, client)

    assert len(fake.requests) == 3  # 298 permits in chunks of 100
    for request in fake.requests:
        assert request.url.params["$where"].startswith("role = 'contractor' AND permit_number in (")
        assert request.url.params["$select"].split(",") == list(datasf.CONTACT_COLUMNS)
    assert {r.role for r in rows} == {"contractor"}
    assert len(rows) == sum(1 for r in CONTACT_ROWS if r["role"] == "contractor")


def test_contact_values_are_typed(client):
    rows = datasf.fetch_contractor_contacts(["202202147891"], client)
    owner = next(r for r in rows if r.license1 == "OWNER")
    assert owner.contact_id == 1114842
    assert owner.pts_agent_id == 2583370
    assert owner.from_date == datetime(2026, 9, 15)
    assert owner.to_date is None
    assert owner.license2 is None


def test_no_permit_numbers_means_no_requests(client, fake):
    assert datasf.fetch_contractor_contacts([], client) == []
    assert fake.requests == []


def test_quotes_inside_permit_numbers_are_escaped():
    assert datasf._quote("O'Brien") == "'O''Brien'"


# --- failures --------------------------------------------------------------------------------


def make_client_with(responses):
    fake = FakeDataSF(responses)
    return fake, datasf.make_client(transport=httpx2.MockTransport(fake))


def test_throttling_is_retried_with_backoff(no_sleep):
    fake, http = make_client_with([httpx2.Response(429), httpx2.Response(503)])
    rows = datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), http)
    assert len(rows) == 329
    assert no_sleep == [2, 8]


def test_connection_errors_are_retried(no_sleep):
    fake, http = make_client_with([httpx2.ConnectError("network down")])
    assert len(datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), http)) == 329
    assert no_sleep == [2]


def test_gives_up_after_the_last_retry(no_sleep):
    fake, http = make_client_with([httpx2.Response(503)] * 4)
    with pytest.raises(datasf.DataSFUnavailable, match="503, after 4 attempts"):
        datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), http)
    assert no_sleep == [2, 8, 30]


def test_a_rejected_query_is_not_retried(no_sleep):
    fake, http = make_client_with([httpx2.Response(400, text="query.compiler.malformed")])
    with pytest.raises(datasf.DataSFError, match="malformed") as raised:
        datasf.fetch_permits_issued(date(2026, 9, 20), date(2026, 9, 26), http)
    assert not isinstance(raised.value, datasf.DataSFUnavailable)
    assert no_sleep == []


# --- column check ----------------------------------------------------------------------------


def metadata_client(field_names):
    columns = [{"fieldName": name} for name in field_names]
    transport = httpx2.MockTransport(
        lambda request: httpx2.Response(200, json={"columns": columns})
    )
    return datasf.make_client(transport=transport)


def test_missing_columns_is_empty_when_all_are_present():
    http = metadata_client([*datasf.PERMIT_COLUMNS, "data_loaded_at"])
    assert datasf.missing_columns(datasf.PERMITS, http) == set()


def test_missing_columns_names_what_disappeared():
    http = metadata_client([c for c in datasf.PERMIT_COLUMNS if c != "revised_cost"])
    assert datasf.missing_columns(datasf.PERMITS, http) == {"revised_cost"}


# --- parsing edge cases ----------------------------------------------------------------------


def test_blank_and_malformed_values_become_none():
    row = {
        **PERMIT_ROWS[0],
        "street_suffix": "  ",
        "revised_cost": "n/a",
        "completed_date": "",
        "location": None,
    }
    permit = datasf._permit(row)
    assert permit.street_suffix is None
    assert permit.revised_cost is None
    assert permit.completed_date is None
    assert (permit.latitude, permit.longitude) == (None, None)


def test_a_row_without_a_permit_number_is_an_error():
    with pytest.raises(datasf.DataSFError, match="permit_number"):
        datasf._permit({**PERMIT_ROWS[0], "permit_number": None})
