from datetime import date

import pytest
import sqlalchemy as sa

from sitestart.core.clock import Week
from sitestart.core.models import runs
from sitestart.core.outcome import Outcome
from sitestart.scheduler import run_week as scheduler

WEEK = Week(date(2026, 9, 20))


def recorded_runs(engine):
    with engine.connect() as conn:
        return conn.execute(sa.select(runs).order_by(runs.c.id)).all()


def ok(week, engine=None):
    return Outcome(counts={"rows": 3})


def flagged(week, engine=None):
    return Outcome(counts={"rows": 1}, flags=["CSLB snapshot kept"])


def broken(week, engine=None):
    raise RuntimeError("DataSF down")


def never(week, engine=None):
    raise AssertionError("should not run after a failure")


def test_each_program_runs_in_order_and_is_recorded(committing_engine):
    finished = scheduler.run_week(
        WEEK, engine=committing_engine, programs={"first": ok, "second": flagged}
    )
    assert [name for name, _ in finished] == ["first", "second"]

    first, second = recorded_runs(committing_engine)
    assert (first.program, first.status, first.row_counts) == ("first", "OK", {"rows": 3})
    assert first.week == date(2026, 9, 20)
    assert first.finished_at is not None
    assert (second.status, second.flags) == ("Flagged", ["CSLB snapshot kept"])


def test_a_failure_is_recorded_and_stops_the_sequence(committing_engine):
    with pytest.raises(RuntimeError, match="DataSF down"):
        scheduler.run_week(
            WEEK, engine=committing_engine, programs={"first": ok, "bad": broken, "later": never}
        )
    first, bad = recorded_runs(committing_engine)
    assert first.status == "OK"
    assert (bad.status, bad.error) == ("Failed", "RuntimeError: DataSF down")


def test_through_stops_after_the_named_program(committing_engine):
    finished = scheduler.run_week(
        WEEK, "first", engine=committing_engine, programs={"first": ok, "second": never}
    )
    assert [name for name, _ in finished] == ["first"]


def test_collect_is_the_first_program():
    assert list(scheduler.PROGRAMS)[0] == "collect"


# --- the command -----------------------------------------------------------------------------


def test_command_runs_the_given_week(monkeypatch, capsys):
    calls = []
    monkeypatch.setattr(
        scheduler, "run_week", lambda week, through: calls.append((week, through)) or []
    )
    assert scheduler.main(["--week", "2026-09-20", "--through", "collect"]) == 0
    assert calls == [(WEEK, "collect")]


def test_command_rejects_a_week_that_does_not_start_on_sunday(capsys):
    with pytest.raises(SystemExit) as exit_:
        scheduler.main(["--week", "2026-09-21"])
    assert exit_.value.code == 2
    assert "not a Sunday" in capsys.readouterr().err


def test_command_exits_1_when_a_program_fails(monkeypatch):
    def fail(week, through):
        raise RuntimeError("boom")

    monkeypatch.setattr(scheduler, "run_week", fail)
    assert scheduler.main(["--week", "2026-09-20"]) == 1
