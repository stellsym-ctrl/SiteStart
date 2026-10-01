"""DataSF, San Francisco's open data portal: building permits and their contractor contacts.

What the data looks like and why: docs/data-sources.md. Rows come back as typed records whose
fields match the permits and contacts tables, so a change on DataSF's side touches only this file.
Only contractor contacts are requested, and only the fields we store (ADR-019).
"""

import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx2

from sitestart.core.config import get_config

BASE_URL = "https://data.sf.gov"
PERMITS = "i98e-djp9"
CONTACTS = "3pee-9qhc"

PAGE_SIZE = 50_000
PERMIT_NUMBERS_PER_REQUEST = 100
RETRY_DELAYS = (2, 8, 30)  # seconds between attempts, for throttling and outages

# The DataSF columns each dataset must have. collect checks them before pulling (missing_columns).
PERMIT_COLUMNS = (
    "permit_number",
    "record_id",
    "primary_address_flag",
    "permit_type_definition",
    "status",
    "status_date",
    "filed_date",
    "issued_date",
    "completed_date",
    "description",
    "estimated_cost",
    "revised_cost",
    "street_number",
    "street_number_suffix",
    "street_name",
    "street_suffix",
    "unit",
    "unit_suffix",
    "block",
    "lot",
    "zipcode",
    "neighborhoods_analysis_boundaries",
    "location",
    "reroof",
    "data_as_of",
)
CONTACT_COLUMNS = (
    "id",
    "pts_agent_id",
    "permit_number",
    "role",
    "firm_name",
    "firm_address",
    "firm_city",
    "firm_state",
    "firm_zipcode",
    "license1",
    "license2",
    "from_date",
    "to_date",
    "data_as_of",
)
COLUMNS = {PERMITS: PERMIT_COLUMNS, CONTACTS: CONTACT_COLUMNS}


class DataSFError(RuntimeError):
    """DataSF rejected a request, or answered with something unexpected."""


class DataSFUnavailable(DataSFError):
    """DataSF could not be reached or kept failing after retries. Worth trying again later."""


@dataclass(frozen=True)
class PermitRow:
    """One version of one permit row. A permit has one row per address (ADR-018)."""

    permit_number: str
    record_id: str
    primary_address: bool
    permit_type_definition: str | None
    status: str | None
    status_date: datetime | None
    filed_date: datetime | None
    issued_date: datetime | None
    completed_date: datetime | None
    description: str | None
    estimated_cost: Decimal | None
    revised_cost: Decimal | None
    street_number: str | None
    street_number_suffix: str | None
    street_name: str | None
    street_suffix: str | None
    unit: str | None
    unit_suffix: str | None
    block: str | None
    lot: str | None
    zipcode: str | None
    neighborhood: str | None
    latitude: float | None
    longitude: float | None
    reroof: bool
    data_as_of: datetime


@dataclass(frozen=True)
class ContactRow:
    """One version of one contractor contact on a permit (ADR-018, ADR-019)."""

    contact_id: int
    pts_agent_id: int
    permit_number: str
    role: str
    firm_name: str | None
    firm_address: str | None
    firm_city: str | None
    firm_state: str | None
    firm_zipcode: str | None
    license1: str | None
    license2: str | None
    from_date: datetime | None
    to_date: datetime | None
    data_as_of: datetime


# --- public functions ------------------------------------------------------------------------


def make_client(app_token: str | None = None, **kwargs: Any) -> httpx2.Client:
    headers = {"Accept": "application/json"}
    if app_token:
        headers["X-App-Token"] = app_token
    return httpx2.Client(base_url=BASE_URL, headers=headers, timeout=60, **kwargs)


def fetch_permits_issued(
    first_day: date, last_day: date, client: httpx2.Client | None = None
) -> list[PermitRow]:
    """Every permit row issued from first_day through last_day, both inclusive.

    DataSF dates are San Francisco wall-clock times, so the days are Pacific dates.
    """
    where = (
        f"issued_date >= '{first_day.isoformat()}T00:00:00' "
        f"AND issued_date < '{(last_day + timedelta(days=1)).isoformat()}T00:00:00'"
    )
    with _client(client) as http:
        rows = _query(http, PERMITS, {"$select": ",".join(PERMIT_COLUMNS), "$where": where})
        return [_permit(row) for row in rows]


def fetch_contractor_contacts(
    permit_numbers: Iterable[str], client: httpx2.Client | None = None
) -> list[ContactRow]:
    """The contractor contact rows for the given permits, every version DataSF publishes."""
    numbers = sorted(set(permit_numbers))
    contacts: list[ContactRow] = []
    with _client(client) as http:
        for start in range(0, len(numbers), PERMIT_NUMBERS_PER_REQUEST):
            chunk = numbers[start : start + PERMIT_NUMBERS_PER_REQUEST]
            quoted = ",".join(_quote(number) for number in chunk)
            params = {
                "$select": ",".join(CONTACT_COLUMNS),
                "$where": f"role = 'contractor' AND permit_number in ({quoted})",
            }
            contacts.extend(_contact(row) for row in _query(http, CONTACTS, params))
    return contacts


def missing_columns(dataset: str, client: httpx2.Client | None = None) -> set[str]:
    """Columns the pipeline uses that the dataset no longer has. Empty when all is well."""
    with _client(client) as http:
        metadata = _get_json(http, f"/api/views/{dataset}.json", {})
    present = {column["fieldName"] for column in metadata.get("columns", [])}
    return set(COLUMNS[dataset]) - present


# --- requests --------------------------------------------------------------------------------


@contextmanager
def _client(client: httpx2.Client | None) -> Iterator[httpx2.Client]:
    if client is not None:
        yield client
        return
    with make_client(get_config().datasf_app_token) as own:
        yield own


def _query(client: httpx2.Client, dataset: str, params: dict[str, Any]) -> Iterator[dict]:
    """All rows matching params, a page at a time, in a stable order."""
    offset = 0
    while True:
        page_params = {**params, "$order": ":id", "$limit": PAGE_SIZE, "$offset": offset}
        page = _get_json(client, f"/resource/{dataset}.json", page_params)
        if not isinstance(page, list):
            raise DataSFError(f"Expected a list of rows from {dataset}, got {type(page).__name__}")
        yield from page
        if len(page) < PAGE_SIZE:
            return
        offset += PAGE_SIZE


def _get_json(client: httpx2.Client, path: str, params: dict[str, Any]) -> Any:
    for attempt, delay in enumerate((*RETRY_DELAYS, None)):
        try:
            response = client.get(path, params=params)
        except httpx2.TransportError as error:
            problem = f"could not reach DataSF ({error})"
        else:
            if response.status_code == 429 or response.status_code >= 500:
                problem = f"DataSF answered {response.status_code}"
            elif response.status_code >= 400:
                raise DataSFError(f"DataSF rejected {path}: {response.status_code} {response.text}")
            else:
                return response.json()
        if delay is None:
            raise DataSFUnavailable(f"{problem}, after {attempt + 1} attempts")
        time.sleep(delay)


def _quote(value: str) -> str:
    """A SoQL string literal: single quotes, with any quote inside doubled."""
    return "'" + value.replace("'", "''") + "'"


# --- parsing ---------------------------------------------------------------------------------


def _permit(row: dict[str, Any]) -> PermitRow:
    longitude, latitude = _coordinates(row.get("location"))
    return PermitRow(
        permit_number=_required(row, "permit_number"),
        record_id=_required(row, "record_id"),
        primary_address=row.get("primary_address_flag") == "Y",
        permit_type_definition=_text(row.get("permit_type_definition")),
        status=_text(row.get("status")),
        status_date=_timestamp(row.get("status_date")),
        filed_date=_timestamp(row.get("filed_date")),
        issued_date=_timestamp(row.get("issued_date")),
        completed_date=_timestamp(row.get("completed_date")),
        description=_text(row.get("description")),
        estimated_cost=_decimal(row.get("estimated_cost")),
        revised_cost=_decimal(row.get("revised_cost")),
        street_number=_text(row.get("street_number")),
        street_number_suffix=_text(row.get("street_number_suffix")),
        street_name=_text(row.get("street_name")),
        street_suffix=_text(row.get("street_suffix")),
        unit=_text(row.get("unit")),
        unit_suffix=_text(row.get("unit_suffix")),
        block=_text(row.get("block")),
        lot=_text(row.get("lot")),
        zipcode=_text(row.get("zipcode")),
        neighborhood=_text(row.get("neighborhoods_analysis_boundaries")),
        latitude=latitude,
        longitude=longitude,
        reroof=row.get("reroof") == "Y",
        data_as_of=_required_timestamp(row, "data_as_of"),
    )


def _contact(row: dict[str, Any]) -> ContactRow:
    return ContactRow(
        contact_id=int(_required(row, "id")),
        pts_agent_id=int(_required(row, "pts_agent_id")),
        permit_number=_required(row, "permit_number"),
        role=_required(row, "role"),
        firm_name=_text(row.get("firm_name")),
        firm_address=_text(row.get("firm_address")),
        firm_city=_text(row.get("firm_city")),
        firm_state=_text(row.get("firm_state")),
        firm_zipcode=_text(row.get("firm_zipcode")),
        license1=_text(row.get("license1")),
        license2=_text(row.get("license2")),
        from_date=_timestamp(row.get("from_date")),
        to_date=_timestamp(row.get("to_date")),
        data_as_of=_required_timestamp(row, "data_as_of"),
    )


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _required(row: dict[str, Any], key: str) -> str:
    value = _text(row.get(key))
    if value is None:
        raise DataSFError(f"Row is missing {key}: {row}")
    return value


def _timestamp(value: Any) -> datetime | None:
    text = _text(value)
    return datetime.fromisoformat(text) if text else None


def _required_timestamp(row: dict[str, Any], key: str) -> datetime:
    return datetime.fromisoformat(_required(row, key))


def _decimal(value: Any) -> Decimal | None:
    text = _text(value)
    if text is None:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _coordinates(location: Any) -> tuple[float | None, float | None]:
    """DataSF points are GeoJSON: coordinates are [longitude, latitude]."""
    try:
        longitude, latitude = location["coordinates"]
        return float(longitude), float(latitude)
    except (TypeError, KeyError, ValueError):
        return None, None
