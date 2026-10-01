from datetime import date

import sqlalchemy as sa

from sitestart.core.clock import Week
from sitestart.core.models import runs
from sitestart.core.outcome import Outcome
from sitestart.monitoring import repository


def stored(conn, run_id):
    return conn.execute(sa.select(runs).where(runs.c.id == run_id)).one()


def test_a_started_run_is_running(conn):
    run_id = repository.start_run(conn, "collect", Week(date(2026, 9, 20)))
    run = stored(conn, run_id)
    assert (run.program, run.status, run.week) == ("collect", "Running", date(2026, 9, 20))
    assert run.finished_at is None


def test_a_run_without_a_week(conn):
    assert stored(conn, repository.start_run(conn, "sync")).week is None


def test_finishing_records_counts_and_flags(conn):
    run_id = repository.start_run(conn, "collect")
    repository.finish_run(conn, run_id, Outcome(counts={"permit_rows_added": 5}, flags=["late"]))
    run = stored(conn, run_id)
    assert (run.status, run.row_counts, run.flags) == (
        "Flagged",
        {"permit_rows_added": 5},
        ["late"],
    )
    assert run.finished_at is not None


def test_failing_records_the_error(conn):
    run_id = repository.start_run(conn, "collect")
    repository.fail_run(conn, run_id, "CollectError: DataSF down")
    run = stored(conn, run_id)
    assert (run.status, run.error) == ("Failed", "CollectError: DataSF down")
