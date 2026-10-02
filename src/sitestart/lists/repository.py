"""The lists and list_items tables. Only this file reads or writes them (ADR-012)."""

from collections.abc import Sequence
from datetime import date

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Row

from sitestart.core.models import list_items, lists

REBUILDABLE = ("Draft",)  # lists already reviewed, approved, sent or skipped are left alone
SENDABLE = ("Draft", "Ready", "Needs review", "Approved")


def save_draft(
    conn: Connection, customer_id: int, week: date, lead_ids: Sequence[int]
) -> int | None:
    """Creates the customer's list for the week, or rebuilds it if it is still a Draft.

    Returns the list's id, or None if the list has moved past Draft and was left alone.
    """
    existing = conn.execute(
        sa.select(lists).where(lists.c.customer_id == customer_id, lists.c.week == week)
    ).first()
    if existing is not None and existing.status not in REBUILDABLE:
        return None
    if existing is None:
        list_id = conn.execute(
            sa.insert(lists).values(customer_id=customer_id, week=week).returning(lists.c.id)
        ).scalar_one()
    else:
        list_id = existing.id
        conn.execute(sa.delete(list_items).where(list_items.c.list_id == list_id))
    if lead_ids:
        conn.execute(
            sa.insert(list_items),
            [
                {"list_id": list_id, "lead_id": lead_id, "position": position}
                for position, lead_id in enumerate(lead_ids, start=1)
            ],
        )
    return list_id


def sent_lead_ids(conn: Connection, customer_id: int) -> set[int]:
    """Every lead already on one of the customer's sent lists."""
    statement = (
        sa.select(list_items.c.lead_id)
        .join(lists, lists.c.id == list_items.c.list_id)
        .where(lists.c.customer_id == customer_id, lists.c.status == "Sent")
    )
    return set(conn.execute(statement).scalars())


def week_lists(conn: Connection, week: date) -> list[Row]:
    """The week's lists, by customer."""
    statement = sa.select(lists).where(lists.c.week == week).order_by(lists.c.customer_id)
    return list(conn.execute(statement))


def list_lead_ids(conn: Connection, list_id: int) -> list[int]:
    """The lead ids on a list, in list order."""
    statement = (
        sa.select(list_items.c.lead_id)
        .where(list_items.c.list_id == list_id)
        .order_by(list_items.c.position)
    )
    return list(conn.execute(statement).scalars())


def mark_sent(conn: Connection, week: date, customer_id: int | None = None) -> int:
    """Marks the week's unsent lists Sent, for one customer or all. Returns how many."""
    statement = (
        sa.update(lists)
        .where(lists.c.week == week, lists.c.status.in_(SENDABLE))
        .values(status="Sent", sent_at=sa.func.now())
    )
    if customer_id is not None:
        statement = statement.where(lists.c.customer_id == customer_id)
    return conn.execute(statement).rowcount
