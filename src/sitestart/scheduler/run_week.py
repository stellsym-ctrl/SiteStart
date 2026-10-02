"""The Sunday sequence for one week, run by one command now and by run_hourly.py in Stage B.

    python -m sitestart.scheduler.run_week                                # the week just ended
    python -m sitestart.scheduler.run_week --week 2026-09-20 --through collect

Each program's run is recorded in the runs table, whatever happens. The sequence stops at the
first program that fails. Programs are added to PROGRAMS as they are built.
"""

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from datetime import date

from sqlalchemy.engine import Engine

from sitestart.core import clock
from sitestart.core.clock import Week
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.ingestion import collect
from sitestart.leads import enrich, label, match
from sitestart.lists import build_lists
from sitestart.monitoring import repository as runs

Program = Callable[..., Outcome]

# In the order they run. Each takes the week and an optional engine.
PROGRAMS: dict[str, Program] = {
    "collect": collect.run,
    "match": match.run,
    "enrich": enrich.run,  # before label (ADR-027)
    "label": label.run,
    "build_lists": build_lists.run,
}

log = logging.getLogger(__name__)


def run_week(
    week: Week,
    through: str | None = None,
    *,
    engine: Engine | None = None,
    programs: dict[str, Program] | None = None,
) -> list[tuple[str, Outcome]]:
    """Runs the programs in order, up to and including `through`. Re-raises the first failure."""
    programs = PROGRAMS if programs is None else programs
    finished: list[tuple[str, Outcome]] = []
    for name, program in programs.items():
        with transaction(engine) as conn:
            run_id = runs.start_run(conn, name, week)
        log.info("%s: starting for the week of %s", name, week)
        try:
            outcome = program(week, engine=engine)
        except Exception as error:
            with transaction(engine) as conn:
                runs.fail_run(conn, run_id, f"{type(error).__name__}: {error}")
            raise
        with transaction(engine) as conn:
            runs.finish_run(conn, run_id, outcome)
        log.info("%s: %s %s", name, outcome.status, outcome.counts)
        finished.append((name, outcome))
        if name == through:
            break
    return finished


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the Sunday sequence for one week.")
    parser.add_argument(
        "--week",
        type=_week,
        help="the week's Sunday, e.g. 2026-09-20 (default: the week just ended)",
    )
    parser.add_argument(
        "--through", choices=list(PROGRAMS), help="stop after this program (default: run all)"
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    week = args.week or Week.just_ended(clock.now())
    try:
        finished = run_week(week, args.through)
    except Exception:
        log.exception("Stopped: a program failed. Its run is recorded as Failed.")
        return 1
    for name, outcome in finished:
        print(f"{name}: {outcome.status}  {outcome.counts}")
        for flag in outcome.flags:
            print(f"  flag: {flag}")
        for note in outcome.notes:
            print(f"  {note}")
    return 0


def _week(text: str) -> Week:
    try:
        return Week(date.fromisoformat(text))
    except ValueError as error:
        raise argparse.ArgumentTypeError(f"{text} is not a Sunday date (YYYY-MM-DD)") from error


if __name__ == "__main__":
    sys.exit(main())
