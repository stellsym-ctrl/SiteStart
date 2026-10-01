"""One-time load of past permits and their contractor contacts into DATABASE_URL.

    python scripts/backfill_history.py              # 3 years, up to the end of the week just ended
    python scripts/backfill_history.py --years 1

Takes about 5 minutes for 3 years. Safe to stop and run again. Run collect afterwards to load the
CSLB snapshot.
"""

import argparse
import logging
import sys
import time
from datetime import date, timedelta

from sitestart.core import clock
from sitestart.core.clock import Week
from sitestart.core.config import get_config
from sitestart.ingestion.backfill import backfill
from sitestart.integrations import datasf


def years_before(day: date, years: int) -> date:
    """The day after the same date `years` earlier, so the range covers exactly that many years."""
    try:
        earlier = day.replace(year=day.year - years)
    except ValueError:  # Feb 29 in a year that has none
        earlier = day.replace(year=day.year - years, day=28)
    return earlier + timedelta(days=1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--years", type=int, default=3, help="how many years back (default: 3)")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    logging.getLogger("httpx2").setLevel(logging.WARNING)

    last_day = Week.just_ended(clock.now()).end
    first_day = years_before(last_day, args.years)
    print(f"Backfilling permits issued {first_day} to {last_day}")
    started = time.monotonic()
    with datasf.make_client(get_config().datasf_app_token) as client:
        totals = backfill(first_day, last_day, client=client)
    print(f"Done in {time.monotonic() - started:.0f}s: {totals}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
