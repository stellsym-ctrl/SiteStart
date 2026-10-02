"""Loads customers from a CSV file into DATABASE_URL, adding new ones and updating existing ones.

    python scripts/load_customers.py path/to/customers.csv

Columns and format: src/sitestart/customers/csv_import.py. An example with made-up customers is
in tests/fixtures/customers/example_customers.csv. Keep the real file outside the repository.
"""

import argparse
import sys
from pathlib import Path

from sitestart.core.database import transaction
from sitestart.customers.csv_import import CustomerFileError, read_customers
from sitestart.customers.repository import save_customer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    try:
        records = read_customers(args.path)
    except CustomerFileError as error:
        print(error, file=sys.stderr)
        return 1
    with transaction() as conn:
        for record in records:
            save_customer(conn, record)
    for record in records:
        print(f"{record.status:9} {record.name} <{record.emails[0]}>")
    print(f"Loaded {len(records)} customers.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
