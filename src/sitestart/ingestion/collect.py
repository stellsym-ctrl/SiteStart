"""Program: collect (steps 1-3).

Appends the permits issued in the batch week and the 4 weeks before it, with their contractor
contacts (ADR-022), then replaces the CSLB snapshot (ADR-008). If CSLB fails, a snapshot up to
14 days old is kept and the run is flagged (ADR-023). Safe to run again: row versions already
stored are skipped (ADR-018).
"""

import logging
import tempfile
from datetime import date, timedelta
from pathlib import Path

import httpx2
from sqlalchemy.engine import Engine

from sitestart.core import clock
from sitestart.core.clock import Week
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.ingestion import repository
from sitestart.integrations import cslb, datasf

LOOKBACK_WEEKS = 4  # ADR-022
SNAPSHOT_MAX_AGE = timedelta(days=14)  # ADR-023

log = logging.getLogger(__name__)


class CollectError(RuntimeError):
    """collect could not finish; nothing about the week's leads can be trusted."""


def run(
    week: Week,
    *,
    engine: Engine | None = None,
    today: date | None = None,
    datasf_client: httpx2.Client | None = None,
    cslb_client: httpx2.Client | None = None,
) -> Outcome:
    today = today or clock.now().date()

    missing = sorted(
        f"{dataset}.{column}"
        for dataset in (datasf.PERMITS, datasf.CONTACTS)
        for column in datasf.missing_columns(dataset, datasf_client)
    )
    if missing:
        raise CollectError(f"DataSF no longer has columns the pipeline uses: {', '.join(missing)}")

    first_day = week.start - timedelta(weeks=LOOKBACK_WEEKS)
    log.info("Pulling permits issued %s to %s", first_day, week.end)
    permit_rows = datasf.fetch_permits_issued(first_day, week.end, datasf_client)
    contact_rows = datasf.fetch_contractor_contacts(
        {row.permit_number for row in permit_rows}, datasf_client
    )
    with transaction(engine) as conn:
        permits_added = repository.add_permits(conn, permit_rows)
        contacts_added = repository.add_contacts(conn, contact_rows)

    outcome = Outcome(
        counts={
            "permit_rows_pulled": len(permit_rows),
            "permit_rows_added": permits_added,
            "contact_rows_pulled": len(contact_rows),
            "contact_rows_added": contacts_added,
        }
    )
    outcome.counts["licenses_loaded"] = _refresh_contractors(engine, today, cslb_client, outcome)
    return outcome


def _refresh_contractors(
    engine: Engine | None, today: date, client: httpx2.Client | None, outcome: Outcome
) -> int:
    """Replaces the CSLB snapshot, or keeps a recent one if CSLB fails (ADR-023)."""
    try:
        with tempfile.TemporaryDirectory() as folder:
            log.info("Downloading the CSLB License Master")
            path = cslb.download_license_master(Path(folder) / "MasterLicenseData.csv", client)
            with transaction(engine) as conn:
                return repository.replace_contractors(conn, cslb.read_licenses(path), today)
    except cslb.CSLBError as error:
        with transaction(engine) as conn:
            snapshot = repository.contractors_list_date(conn)
        if snapshot is None or today - snapshot > SNAPSHOT_MAX_AGE:
            stored = f"the stored one is from {snapshot}" if snapshot else "none is stored"
            raise CollectError(
                f"CSLB download failed and no snapshot is recent enough ({stored}): {error}"
            ) from error
        log.warning("CSLB download failed; keeping the snapshot from %s: %s", snapshot, error)
        outcome.flags.append(
            f"CSLB download failed, so the license snapshot from {snapshot} was kept: {error}"
        )
        return 0
