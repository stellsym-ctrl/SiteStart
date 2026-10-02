"""The permits, contacts and contractors tables. Only this file reads or writes them (ADR-012).

Permits and contacts are append-only; a row version already stored is skipped, and the current
version is the newest one (ADR-018). Contractors is replaced by each CSLB download (ADR-008).
"""

from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import asdict, astuple
from datetime import date, datetime, time, timedelta
from itertools import batched

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import distinct_on, insert
from sqlalchemy.engine import Connection, Row

from sitestart.core.models import contacts, contractors, permits
from sitestart.integrations.cslb import LicenseRow
from sitestart.integrations.datasf import ContactRow, PermitRow

ROWS_PER_INSERT = 1000  # well under Postgres's limit of 65,535 parameters per statement

# --- writes ----------------------------------------------------------------------------------


def add_permits(conn: Connection, rows: Iterable[PermitRow]) -> int:
    """Appends permit row versions not already stored. Returns how many were new."""
    return _append(conn, permits, rows, ["record_id", "data_as_of"])


def add_contacts(conn: Connection, rows: Iterable[ContactRow]) -> int:
    """Appends contact row versions not already stored. Returns how many were new."""
    return _append(conn, contacts, rows, ["contact_id", "pts_agent_id", "role", "data_as_of"])


def replace_contractors(conn: Connection, rows: Iterable[LicenseRow], list_date: date) -> int:
    """Swaps the whole contractors table for a new CSLB download, in the caller's transaction.

    If anything fails part way, rolling back the transaction restores the previous snapshot.
    """
    conn.execute(sa.text("TRUNCATE contractors"))
    columns = [column.name for column in contractors.columns]
    loaded = 0
    # COPY is the fastest way into Postgres: about 245,000 rows in seconds.
    cursor = conn.connection.driver_connection.cursor()
    with cursor, cursor.copy(f"COPY contractors ({', '.join(columns)}) FROM STDIN") as copy:
        for row in rows:
            copy.write_row((*astuple(row), list_date))
            loaded += 1
    return loaded


def _append(conn: Connection, table: sa.Table, rows: Iterable, version_key: list[str]) -> int:
    added = 0
    for chunk in batched((asdict(row) for row in rows), ROWS_PER_INSERT):
        statement = (
            insert(table)
            .values(list(chunk))
            .on_conflict_do_nothing(index_elements=version_key)
            .returning(table.c.id)  # only rows actually inserted come back
        )
        added += len(conn.execute(statement).all())
    return added


# --- reads -----------------------------------------------------------------------------------


def current_permits_issued(conn: Connection, first_day: date, last_day: date) -> list[Row]:
    """The current version of every permit issued from first_day through last_day, inclusive.

    The issue date is read from the current version, so a permit whose newest version moved its
    issue date out of the range is left out.
    """
    start = datetime.combine(first_day, time())
    end = datetime.combine(last_day + timedelta(days=1), time())
    in_range = sa.select(permits.c.permit_number).where(
        permits.c.issued_date >= start, permits.c.issued_date < end
    )
    current = _current_permits(permits.c.permit_number.in_(in_range))
    statement = (
        sa.select(current)
        .where(current.c.issued_date >= start, current.c.issued_date < end)
        .order_by(current.c.permit_number)
    )
    return list(conn.execute(statement))


def current_permits(conn: Connection, permit_numbers: Sequence[str]) -> dict[str, Row]:
    """The current version of each given permit that is stored, by permit number."""
    current = _current_permits(permits.c.permit_number.in_(list(permit_numbers)))
    return {row.permit_number: row for row in conn.execute(sa.select(current))}


def current_contractor_contacts(
    conn: Connection, permit_numbers: Sequence[str]
) -> dict[str, list[Row]]:
    """The current version of each contractor contact on the given permits, by permit number."""
    key = (contacts.c.contact_id, contacts.c.pts_agent_id, contacts.c.role)
    statement = (
        sa.select(contacts)
        .ext(distinct_on(*key))
        .where(contacts.c.permit_number.in_(list(permit_numbers)), contacts.c.role == "contractor")
        .order_by(*key, contacts.c.data_as_of.desc(), contacts.c.id.desc())
    )
    found: dict[str, list[Row]] = defaultdict(list)
    for row in conn.execute(statement):
        found[row.permit_number].append(row)
    return dict(found)


def licenses(conn: Connection, license_numbers: Sequence[str]) -> dict[str, Row]:
    """The CSLB record for each given license number that is in the current snapshot."""
    statement = sa.select(contractors).where(
        contractors.c.license_number.in_(list(license_numbers))
    )
    return {row.license_number: row for row in conn.execute(statement)}


def contractor_activity(
    conn: Connection, license_numbers: Sequence[str], first_day: date, last_day: date
) -> dict[str, int]:
    """For each license, how many permits issued from first_day through last_day name it as
    contractor. Leading zeros are ignored on both sides, as in match ("000092" is license 92).
    """
    trimmed = sa.func.trim(contacts.c.license1)
    license_number = sa.case(
        (trimmed.regexp_match("^[0-9]+$"), sa.func.ltrim(trimmed, "0")), else_=trimmed
    )
    start = datetime.combine(first_day, time())
    end = datetime.combine(last_day + timedelta(days=1), time())
    current = _current_permits(
        permits.c.permit_number.in_(
            sa.select(permits.c.permit_number).where(
                permits.c.issued_date >= start, permits.c.issued_date < end
            )
        )
    )
    issued_in_range = sa.select(current.c.permit_number).where(
        current.c.issued_date >= start, current.c.issued_date < end
    )
    statement = (
        sa.select(
            license_number.label("license_number"),
            sa.func.count(sa.distinct(contacts.c.permit_number)),
        )
        .where(
            contacts.c.role == "contractor",
            contacts.c.permit_number.in_(issued_in_range),
            license_number.in_([n.lstrip("0") or n for n in license_numbers]),
        )
        .group_by(license_number)
    )
    return dict(conn.execute(statement).all())


def contractors_list_date(conn: Connection) -> date | None:
    """The date of the stored CSLB snapshot, or None if there isn't one."""
    return conn.execute(sa.select(sa.func.max(contractors.c.list_date))).scalar_one()


def _current_permits(condition: sa.ColumnElement[bool]) -> sa.Subquery:
    """Newest primary-address version of each permit matching `condition` (ADR-018)."""
    return (
        sa.select(permits)
        .ext(distinct_on(permits.c.permit_number))
        .where(permits.c.primary_address, condition)
        .order_by(permits.c.permit_number, permits.c.data_as_of.desc(), permits.c.id.desc())
        .subquery()
    )
