"""build_lists, its filters and its files, on the saved sample week."""

import csv
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from openpyxl import load_workbook

from fakes import FakeClaude, sample_contacts, sample_licenses, sample_permits
from sitestart.core.clock import Week
from sitestart.core.models import lists
from sitestart.customers import repository as customers
from sitestart.customers.csv_import import read_customers
from sitestart.ingestion import repository as ingestion
from sitestart.leads import enrich, label, match
from sitestart.lists import build_lists, export
from sitestart.lists import repository as list_store

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)
DEFAULT = Decimal("25000")
EXAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "customers" / "example_customers.csv"


# --- filters, without a database -------------------------------------------------------------


def lead(**fields):
    base = dict(
        id=1,
        permit_number="1",
        value=Decimal("100000"),
        zipcode="94110",
        category="Tenant improvement",
        contractor_type="General",
        license_number="123456",
        activity=3,
    )
    return SimpleNamespace(**{**base, **fields})


def customer(**fields):
    base = dict(
        zip_codes=[], categories=[], minimum_value=None, contractor_type=None, excluded_licenses=[]
    )
    return SimpleNamespace(**{**base, **fields})


def test_blank_filters_let_everything_through():
    assert build_lists.wanted(lead(), customer(), DEFAULT)


@pytest.mark.parametrize(
    ("filters", "passes"),
    [
        ({"zip_codes": ["94110"]}, True),
        ({"zip_codes": ["94111"]}, False),
        ({"categories": ["Tenant improvement"]}, True),
        ({"categories": ["Roofing"]}, False),
        ({"minimum_value": Decimal("100000")}, True),
        ({"minimum_value": Decimal("100001")}, False),
        ({"contractor_type": "Specialty"}, False),
        ({"excluded_licenses": ["0123456"]}, False),  # zero padding ignored
    ],
)
def test_each_filter(filters, passes):
    assert build_lists.wanted(lead(), customer(**filters), DEFAULT) is passes


def test_a_customer_minimum_can_only_raise_the_default():
    small = lead(value=Decimal("20000"))
    assert not build_lists.wanted(small, customer(minimum_value=Decimal("10000")), DEFAULT)


def test_an_unlabelled_lead_only_reaches_customers_without_a_category_filter():
    unlabelled = lead(category=None)
    assert build_lists.wanted(unlabelled, customer(), DEFAULT)
    assert not build_lists.wanted(unlabelled, customer(categories=["Tenant improvement"]), DEFAULT)


def test_choose_sorts_by_value_then_activity_drops_sent_and_keeps_25():
    many = [lead(id=i, permit_number=str(i), value=Decimal(30000 + i)) for i in range(40)]
    tie = [lead(id=100, permit_number="a", activity=1), lead(id=101, permit_number="b", activity=9)]
    chosen = build_lists.choose(many + tie, customer(), {39}, DEFAULT)
    assert len(chosen) == 25
    assert [c.id for c in chosen[:2]] == [101, 100]  # same value: more active contractor first
    assert 39 not in [c.id for c in chosen]


@pytest.mark.parametrize(
    ("cslb", "tidy"),
    [
        ("SKYLINE CONSTRUCTION INC", "Skyline Construction Inc"),
        ("ESSA'S REMODELING", "Essa's Remodeling"),
        ("G B GROUP INC THE", "G B Group Inc The"),
        ("LITTLEJOHN-REULAND CORPORATION", "Littlejohn-Reuland Corporation"),
        ("BAY AREA HVAC LLC", "Bay Area HVAC LLC"),
        ("METCON TI, INC.", "Metcon TI, Inc."),
        ("WCI-GC INC", "Wci-GC Inc"),
        ("MC GUIRE AND HESTER", "Mc Guire And Hester"),
        (None, ""),
    ],
)
def test_contractor_names_are_tidied(cslb, tidy):
    assert export.contractor_name(cslb) == tidy


# --- the program -----------------------------------------------------------------------------


@pytest.fixture
def labelled_week(committing_engine):
    """The sample week through match, enrich and label, plus the example customers."""
    with committing_engine.begin() as conn:
        ingestion.add_permits(conn, sample_permits())
        ingestion.add_contacts(conn, sample_contacts())
        ingestion.replace_contractors(conn, sample_licenses(), TODAY)
        for record in read_customers(EXAMPLE):
            customers.save_customer(conn, record)
    match.run(WEEK, engine=committing_engine, today=TODAY)
    enrich.run(WEEK, engine=committing_engine)
    label.run(WEEK, engine=committing_engine, client=FakeClaude().client())
    return committing_engine


def list_sizes(engine):
    with engine.connect() as conn:
        week = list_store.week_lists(conn, WEEK.start)
        names = customers.customers_by_id(conn, [row.customer_id for row in week])
        return {
            names[row.customer_id].name: len(list_store.list_lead_ids(conn, row.id)) for row in week
        }


def test_each_trial_or_active_customer_gets_a_draft_list(labelled_week, tmp_path):
    outcome = build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    sizes = list_sizes(labelled_week)
    assert set(sizes) == {"Example Tile Supply", "Example Downtown Glass", "Example Any Leads"}
    assert sizes["Example Any Leads"] == 25
    assert 0 < sizes["Example Downtown Glass"] <= 25
    assert outcome.counts["lists"] == 3


def test_filters_hold_on_the_real_week(labelled_week, tmp_path):
    build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    excel = next(tmp_path.glob("*/*example-downtown-glass.csv"))
    with excel.open() as file:
        listed = list(csv.DictReader(file))
    assert listed
    for row in listed:
        assert row["ZIP code"] in {"94104", "94105", "94108", "94111"}
        assert row["Category"] == "Tenant improvement"
        assert float(row["Value"]) >= 100000
        assert row["Contractor type"] == "General"
        assert row["License"] != "727637"
    values = [float(row["Value"]) for row in listed]
    assert values == sorted(values, reverse=True)


def test_files_are_written_for_each_customer(labelled_week, tmp_path):
    build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    folder = tmp_path / "2026-09-20"
    names = sorted(path.name for path in folder.iterdir())
    assert "2026-09-20-example-any-leads.xlsx" in names
    assert len(names) == 9  # Excel, CSV and email table for 3 customers

    book = load_workbook(folder / "2026-09-20-example-any-leads.xlsx")
    sheet = book["Leads"]
    assert [cell.value for cell in sheet[1]] == list(export.COLUMNS)
    assert sheet.max_row == 26
    link = sheet.cell(2, len(export.COLUMNS))
    assert link.hyperlink.target.startswith("https://dbiweb02.sfgov.org/dbipts/")
    email = (folder / "2026-09-20-example-any-leads.html").read_text()
    assert "25 new leads" in email and "The other 15 are in the attached file." in email


def test_running_again_rebuilds_drafts_but_leaves_sent_lists_alone(labelled_week, tmp_path):
    build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    with labelled_week.begin() as conn:
        glass = customers.customer_by_email(conn, "sales@example-glass.test")
        list_store.mark_sent(conn, WEEK.start, glass.id)
    again = build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    assert (again.counts["lists"], again.counts["left_alone"]) == (2, 1)
    with labelled_week.connect() as conn:
        statuses = {row.status for row in conn.execute(sa.select(lists.c.status))}
    assert statuses == {"Draft", "Sent"}


def test_a_lead_already_sent_to_a_customer_is_never_listed_again(labelled_week, tmp_path):
    build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    with labelled_week.begin() as conn:
        anything = customers.customer_by_email(conn, "hello@example-any.test")
        week_list = next(
            row for row in list_store.week_lists(conn, WEEK.start) if row.customer_id == anything.id
        )
        first_lead = list_store.list_lead_ids(conn, week_list.id)[0]
        # The same lead, sent on an earlier week's list.
        earlier = list_store.save_draft(conn, anything.id, WEEK.previous().start, [first_lead])
        conn.execute(sa.update(lists).where(lists.c.id == earlier).values(status="Sent"))
    build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    with labelled_week.connect() as conn:
        assert first_lead not in list_store.list_lead_ids(conn, week_list.id)


def test_small_lists_and_unlabelled_leads_are_noted(labelled_week, tmp_path):
    with labelled_week.begin() as conn:
        customers.save_customer(
            conn,
            customers.CustomerRecord("Tiny Co", ["tiny@example.test"], zip_codes=["94130"]),
        )
    outcome = build_lists.run(WEEK, engine=labelled_week, output=tmp_path)
    assert "Tiny Co: only 0 leads this week" in outcome.notes
