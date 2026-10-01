"""History for the permits and contacts tables, a month at a time (scripts/backfill_history.py).

Each month is committed on its own, so an interrupted backfill can simply be run again: row
versions already stored are skipped (ADR-018). Only contractor contacts are pulled (ADR-019).
The CSLB snapshot is left to collect.
"""

import logging
from collections import Counter
from collections.abc import Iterator
from datetime import date, timedelta

import httpx2
from sqlalchemy.engine import Engine

from sitestart.core.database import transaction
from sitestart.ingestion import repository
from sitestart.integrations import datasf

log = logging.getLogger(__name__)


def months(first_day: date, last_day: date) -> Iterator[tuple[date, date]]:
    """Calendar-month pieces of the range, both ends inclusive."""
    start = first_day
    while start <= last_day:
        next_month = (start.replace(day=1) + timedelta(days=32)).replace(day=1)
        end = min(next_month - timedelta(days=1), last_day)
        yield start, end
        start = end + timedelta(days=1)


def backfill(
    first_day: date,
    last_day: date,
    *,
    engine: Engine | None = None,
    client: httpx2.Client | None = None,
) -> dict[str, int]:
    """Pulls and stores permits issued in the range and their contractor contacts."""
    totals: Counter[str] = Counter()
    for start, end in months(first_day, last_day):
        permit_rows = datasf.fetch_permits_issued(start, end, client)
        contact_rows = datasf.fetch_contractor_contacts(
            {row.permit_number for row in permit_rows}, client
        )
        with transaction(engine) as conn:
            added_permits = repository.add_permits(conn, permit_rows)
            added_contacts = repository.add_contacts(conn, contact_rows)
        totals.update(
            permit_rows_pulled=len(permit_rows),
            permit_rows_added=added_permits,
            contact_rows_pulled=len(contact_rows),
            contact_rows_added=added_contacts,
        )
        log.info(
            "%s to %s: %d permit rows (%d new), %d contacts (%d new)",
            start,
            end,
            len(permit_rows),
            added_permits,
            len(contact_rows),
            added_contacts,
        )
    return dict(totals)
