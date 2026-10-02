"""Customers from a CSV file, until Stripe and Tally sync exists (Stage B).

Columns: name, emails, status, zip_codes, categories, minimum_value, contractor_type,
excluded_licenses. Lists inside a cell are separated by semicolons. Blank means no filter.
Keep the real file outside the repository: it holds customers' details.
"""

import csv
from decimal import Decimal, InvalidOperation
from pathlib import Path

from sitestart.core.models import CUSTOMER_STATUSES
from sitestart.customers.repository import CustomerRecord

COLUMNS = (
    "name",
    "emails",
    "status",
    "zip_codes",
    "categories",
    "minimum_value",
    "contractor_type",
    "excluded_licenses",
)
CONTRACTOR_TYPES = ("General", "Specialty")


class CustomerFileError(ValueError):
    """A row in the customers file can't be used; the message names the row and the problem."""


def read_customers(path: Path) -> list[CustomerRecord]:
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.DictReader(file)
        missing = set(COLUMNS) - set(reader.fieldnames or ())
        if missing:
            raise CustomerFileError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        return [_record(row, line) for line, row in enumerate(reader, start=2)]


def _record(row: dict[str, str], line: int) -> CustomerRecord:
    def fail(problem: str) -> CustomerFileError:
        return CustomerFileError(f"Row {line} ({row.get('name') or 'no name'}): {problem}")

    name = (row["name"] or "").strip()
    emails = [email.lower() for email in _list(row["emails"])]
    if not name or not emails:
        raise fail("a name and at least one email are required")
    status = (row["status"] or "").strip() or "Trial"
    if status not in CUSTOMER_STATUSES:
        raise fail(f"status must be one of {', '.join(CUSTOMER_STATUSES)}")
    contractor_type = (row["contractor_type"] or "").strip() or None
    if contractor_type not in (None, *CONTRACTOR_TYPES):
        raise fail("contractor_type must be General, Specialty or blank")
    minimum = (row["minimum_value"] or "").replace("$", "").replace(",", "").strip()
    try:
        minimum_value = Decimal(minimum) if minimum else None
    except InvalidOperation as error:
        raise fail(f"minimum_value {row['minimum_value']!r} isn't a number") from error
    return CustomerRecord(
        name=name,
        emails=emails,
        status=status,
        zip_codes=_list(row["zip_codes"]),
        categories=_list(row["categories"]),
        minimum_value=minimum_value,
        contractor_type=contractor_type,
        excluded_licenses=_list(row["excluded_licenses"]),
    )


def _list(cell: str | None) -> list[str]:
    return [part.strip() for part in (cell or "").split(";") if part.strip()]
