"""The leads and label_examples tables. Only this file reads or writes them (ADR-012)."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date
from decimal import Decimal
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from sitestart.core.models import label_examples as label_examples_table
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


# --- enrich ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Enrichment:
    """What enrich adds to a lead."""

    permit_number: str
    address: str | None
    zipcode: str | None
    neighborhood: str | None
    contractor_name: str | None
    contractor_phone: str | None
    contractor_type: str | None
    activity: int | None
    issued_date: date | None = None


def week_leads(conn: Connection, week: date) -> list[sa.Row]:
    """The Leads that belong to the given week's lists, by permit number."""
    statement = (
        sa.select(leads)
        .where(leads.c.status == "Lead", leads.c.week == week)
        .order_by(leads.c.permit_number)
    )
    return list(conn.execute(statement))


def save_enrichment(conn: Connection, enrichments: Iterable[Enrichment]) -> int:
    """Stores enrich's fields on each lead that is still a Lead. Returns how many were updated."""
    updated = 0
    for enrichment in enrichments:
        values = asdict(enrichment)
        permit_number = values.pop("permit_number")
        result = conn.execute(
            sa.update(leads)
            .where(leads.c.permit_number == permit_number, leads.c.status == "Lead")
            .values(**values, updated_at=sa.func.now())
        )
        updated += result.rowcount
    return updated


def merge_leads(
    conn: Connection,
    keeper: str,
    merged: Sequence[str],
    value: Decimal,
    merged_permit_numbers: Sequence[str],
) -> None:
    """Folds duplicate Leads into one (ADR-025, ADR-026).

    The keeper takes the summed value and lists every permit merged into it; the others become
    Excluded, "merged into <keeper>". This is the only change to a Lead's status after match.
    """
    conn.execute(
        sa.update(leads)
        .where(leads.c.permit_number == keeper, leads.c.status == "Lead")
        .values(
            value=value,
            merged_permit_numbers=list(merged_permit_numbers),
            updated_at=sa.func.now(),
        )
    )
    conn.execute(
        sa.update(leads)
        .where(leads.c.permit_number.in_(list(merged)), leads.c.status == "Lead")
        .values(
            status="Excluded",
            reason=f"merged into {keeper}",
            merged_permit_numbers=[],
            updated_at=sa.func.now(),
        )
    )


# --- label -----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Labelling:
    """What label decides for one lead (ADR-009, ADR-028)."""

    permit_number: str
    category: str | None
    summary: str | None
    label_source: str | None  # "rules" or "claude"


def leads_to_label(conn: Connection, week: date) -> list[sa.Row]:
    """The week's Leads without a summary yet: new ones, and any Claude couldn't reach before."""
    statement = (
        sa.select(leads)
        .where(leads.c.status == "Lead", leads.c.week == week, leads.c.summary.is_(None))
        .order_by(leads.c.permit_number)
    )
    return list(conn.execute(statement))


def save_labels(conn: Connection, labellings: Iterable[Labelling]) -> int:
    """Stores categories and summaries on leads that are still Leads. Returns how many."""
    updated = 0
    for labelling in labellings:
        result = conn.execute(
            sa.update(leads)
            .where(leads.c.permit_number == labelling.permit_number, leads.c.status == "Lead")
            .values(
                category=labelling.category,
                summary=labelling.summary,
                label_source=labelling.label_source,
                updated_at=sa.func.now(),
            )
        )
        updated += result.rowcount
    return updated


def label_examples(conn: Connection) -> list[sa.Row]:
    """Your label corrections, oldest first, shown to Claude as examples."""
    return list(conn.execute(sa.select(label_examples_table).order_by(label_examples_table.c.id)))


# --- for lists -------------------------------------------------------------------------------


def leads_by_id(conn: Connection, ids: Sequence[int]) -> dict[int, sa.Row]:
    """Leads by their id, for building and exporting lists."""
    return {row.id: row for row in conn.execute(sa.select(leads).where(leads.c.id.in_(list(ids))))}
