from decimal import Decimal
from pathlib import Path

import pytest

from sitestart.customers import repository
from sitestart.customers.csv_import import CustomerFileError, read_customers
from sitestart.customers.repository import CustomerRecord

EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "customers" / "example_customers.csv"
HEADER = "name,emails,status,zip_codes,categories,minimum_value,contractor_type,excluded_licenses\n"


def test_the_example_file_reads_into_customers():
    tile, glass, anything, paused = read_customers(EXAMPLE)
    assert tile.zip_codes[:2] == ["94116", "94122"]
    assert tile.categories == ["Kitchen or bath remodel", "Interior remodel"]
    assert tile.minimum_value == Decimal("30000")
    assert glass.emails == ["sales@example-glass.test", "owner@example-glass.test"]
    assert (glass.contractor_type, glass.excluded_licenses) == ("General", ["727637"])
    assert (anything.zip_codes, anything.categories, anything.minimum_value) == ([], [], None)
    assert paused.status == "Paused"


def write(tmp_path, row):
    path = tmp_path / "customers.csv"
    path.write_text(HEADER + row + "\n")
    return path


def test_values_are_tidied(tmp_path):
    (customer,) = read_customers(write(tmp_path, 'Acme, ACME@Example.com ,,,,"$40,000",,'))
    assert (customer.emails, customer.status, customer.minimum_value) == (
        ["acme@example.com"],
        "Trial",
        Decimal("40000"),
    )


@pytest.mark.parametrize(
    ("row", "problem"),
    [
        (",a@example.com,,,,,,", "name and at least one email"),
        ("Acme,a@example.com,Gold,,,,,", "status must be"),
        ("Acme,a@example.com,,,,,Plumber,", "contractor_type"),
        ("Acme,a@example.com,,,,lots,,", "isn't a number"),
    ],
)
def test_bad_rows_are_reported_with_their_row_number(tmp_path, row, problem):
    with pytest.raises(CustomerFileError, match=f"Row 2.*{problem}"):
        read_customers(write(tmp_path, row))


def test_a_file_missing_columns_is_rejected(tmp_path):
    path = tmp_path / "customers.csv"
    path.write_text("name,emails\nAcme,a@example.com\n")
    with pytest.raises(CustomerFileError, match="missing columns"):
        read_customers(path)


def test_saving_again_updates_the_customer_with_the_same_email(conn):
    first = repository.save_customer(conn, CustomerRecord("Acme", ["a@example.com"]))
    again = repository.save_customer(
        conn, CustomerRecord("Acme Inc", ["a@example.com"], status="Active")
    )
    assert first == again
    assert repository.customer_by_email(conn, "A@example.com").name == "Acme Inc"


def test_only_trial_and_active_customers_receive_lists(conn):
    for record in read_customers(EXAMPLE):
        repository.save_customer(conn, record)
    names = [row.name for row in repository.customers_receiving_lists(conn)]
    assert names == ["Example Any Leads", "Example Downtown Glass", "Example Tile Supply"]
