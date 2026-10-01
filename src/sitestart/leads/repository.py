"""The leads and label_examples tables. Only this file reads or writes them (ADR-012)."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from sitestart.core.models import leads

OPEN_STATUSES = ("Waiting", "Hold")  # rechecked each week; Lead and Excluded are final (ADR-024)
ROWS_PER_INSERT = 1000


@dataclass(frozen=True)
class Evaluation:
    """match's verdict on one permit."""

    permit_number: str
    week: date
    status: str
    reason: str | None = None
    license_number: str | None = None
    value: Decimal | None = None


def statuses(conn: Connection, permit_numbers: Sequence[str]) -> dict[str, str]:
    """The current status of each given permit that has been evaluated."""
    statement = sa.select(leads.c.permit_number, leads.c.status).where(
        leads.c.permit_number.in_(list(permit_numbers))
    )
    return dict(conn.execute(statement).all())


def open_permit_numbers(conn: Connection) -> list[str]:
    """Permits still Waiting or on Hold, which match evaluates again each week."""
    statement = (
        sa.select(leads.c.permit_number)
        .where(leads.c.status.in_(OPEN_STATUSES))
        .order_by(leads.c.permit_number)
    )
    return list(conn.execute(statement).scalars())


def save_evaluations(conn: Connection, evaluations: Iterable[Evaluation]) -> int:
    """Adds new permits and updates Waiting and Hold ones. Returns how many rows were written.

    A permit already Lead or Excluded is left exactly as it is, whatever the new evaluation
    says (ADR-024).
    """
    written = 0
    for chunk in batched((asdict(e) for e in evaluations), ROWS_PER_INSERT):
        statement = insert(leads).values(list(chunk))
        statement = statement.on_conflict_do_update(
            index_elements=[leads.c.permit_number],
            set_={
                "week": statement.excluded.week,
                "status": statement.excluded.status,
                "reason": statement.excluded.reason,
                "license_number": statement.excluded.license_number,
                "value": statement.excluded.value,
                "updated_at": sa.func.now(),
            },
            where=leads.c.status.in_(OPEN_STATUSES),
        ).returning(leads.c.id)
        written += len(conn.execute(statement).all())
    return written
