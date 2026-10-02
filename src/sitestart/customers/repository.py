"""The customers table. Only this file reads or writes it (ADR-012)."""

from dataclasses import dataclass, field
from decimal import Decimal

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Row

from sitestart.core.models import customers

RECEIVES_LISTS = ("Trial", "Active")  # Paused and Cancelled customers get no lists


@dataclass(frozen=True)
class CustomerRecord:
    """A customer as entered by hand (Stage A) or synced from Stripe and Tally (Stage B)."""

    name: str
    emails: list[str]
    status: str = "Trial"
    zip_codes: list[str] = field(default_factory=list)
    categories: list[str] = field(default_factory=list)
    minimum_value: Decimal | None = None
    contractor_type: str | None = None
    excluded_licenses: list[str] = field(default_factory=list)


def save_customer(conn: Connection, record: CustomerRecord) -> int:
    """Adds the customer, or updates the one whose emails include the record's first email."""
    values = {
        "name": record.name,
        "emails": record.emails,
        "status": record.status,
        "zip_codes": record.zip_codes,
        "categories": record.categories,
        "minimum_value": record.minimum_value,
        "contractor_type": record.contractor_type,
        "excluded_licenses": record.excluded_licenses,
    }
    existing = customer_by_email(conn, record.emails[0])
    if existing is None:
        return conn.execute(
            sa.insert(customers).values(values).returning(customers.c.id)
        ).scalar_one()
    conn.execute(
        sa.update(customers)
        .where(customers.c.id == existing.id)
        .values(**values, updated_at=sa.func.now())
    )
    return existing.id


def customer_by_email(conn: Connection, email: str) -> Row | None:
    statement = sa.select(customers).where(customers.c.emails.contains([email.strip().lower()]))
    return conn.execute(statement).first()


def customers_receiving_lists(conn: Connection) -> list[Row]:
    """Trial and Active customers, by name."""
    statement = (
        sa.select(customers)
        .where(customers.c.status.in_(RECEIVES_LISTS))
        .order_by(customers.c.name, customers.c.id)
    )
    return list(conn.execute(statement))


def customers_by_id(conn: Connection, ids: list[int]) -> dict[int, Row]:
    statement = sa.select(customers).where(customers.c.id.in_(ids))
    return {row.id: row for row in conn.execute(statement)}
