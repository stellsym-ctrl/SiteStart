"""Marks a week's lists Sent once you've emailed them by hand (Stage A, until send exists).

    python -m sitestart.scheduler.mark_sent --week 2026-09-20
    python -m sitestart.scheduler.mark_sent --week 2026-09-20 --customer orders@example.com

A lead on a Sent list is never put on that customer's lists again.
"""

import argparse
import sys
from collections.abc import Sequence

from sitestart.core.database import transaction
from sitestart.customers import repository as customers
from sitestart.lists import repository as lists
from sitestart.scheduler.run_week import _week


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Mark a week's lists as sent.")
    parser.add_argument("--week", type=_week, required=True, help="the week's Sunday")
    parser.add_argument("--customer", help="one customer's email (default: every customer)")
    args = parser.parse_args(argv)
    with transaction() as conn:
        customer_id = None
        if args.customer:
            customer = customers.customer_by_email(conn, args.customer)
            if customer is None:
                print(f"No customer has the email {args.customer}", file=sys.stderr)
                return 1
            customer_id = customer.id
        marked = lists.mark_sent(conn, args.week.start, customer_id)
    print(f"Marked {marked} lists sent for the week of {args.week}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
