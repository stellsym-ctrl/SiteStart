"""The runs table: one row per program run. Only this file reads or writes it (ADR-012)."""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from sitestart.core.clock import Week
from sitestart.core.models import runs
from sitestart.core.outcome import Outcome


def start_run(conn: Connection, program: str, week: Week | None = None) -> int:
    """Records that a program has started. Returns the run's id."""
    statement = (
        sa.insert(runs)
        .values(program=program, week=week.start if week else None)
        .returning(runs.c.id)
    )
    return conn.execute(statement).scalar_one()


def finish_run(conn: Connection, run_id: int, outcome: Outcome) -> None:
    """Records a run that finished: OK, or Flagged if the program raised flags."""
    conn.execute(
        sa.update(runs)
        .where(runs.c.id == run_id)
        .values(
            finished_at=sa.func.now(),
            status=outcome.status,
            row_counts=outcome.counts,
            flags=outcome.flags,
        )
    )


def fail_run(conn: Connection, run_id: int, error: str) -> None:
    """Records a run that stopped with an error."""
    conn.execute(
        sa.update(runs)
        .where(runs.c.id == run_id)
        .values(finished_at=sa.func.now(), status="Failed", error=error)
    )
