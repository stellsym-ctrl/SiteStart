"""A9: the whole Sunday sequence, run by run_week on the saved sample week (Sep 20-26, 2026).

Every program is the real one, in the order run_week runs them. Only the outside services are
fakes, serving the saved DataSF, CSLB and Claude samples, and the date is fixed.
"""

import csv
from collections import Counter
from datetime import date
from functools import partial
from pathlib import Path

import pytest
import sqlalchemy as sa

from fakes import FakeClaude, FakeCSLB, FakeDataSF, csv_response
from sitestart.core.clock import Week
from sitestart.core.models import leads, runs
from sitestart.customers import repository as customers
from sitestart.customers.csv_import import read_customers
from sitestart.ingestion.collect import CollectError
from sitestart.integrations import cslb, datasf
from sitestart.lists import export
from sitestart.lists import repository as list_store
from sitestart.scheduler import run_week as scheduler

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)  # the Sunday the week is collected
EXAMPLE = Path(__file__).resolve().parents[1] / "fixtures" / "customers" / "example_customers.csv"
RECEIVING = {"Example Tile Supply", "Example Downtown Glass", "Example Any Leads"}  # not Paused
LEAD_FIELDS = [c for c in leads.c if c.name not in ("created_at", "updated_at")]


@pytest.fixture(autouse=True)
def fast_fakes(monkeypatch):
    """The saved CSLB sample is small, and retries shouldn't wait."""
    monkeypatch.setattr(cslb, "MIN_DOWNLOAD_BYTES", 1000)
    monkeypatch.setattr(cslb.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(datasf.time, "sleep", lambda seconds: None)


@pytest.fixture
def new_database(committing_engine):
    """An empty database with the example customers loaded, as before a first live run."""
    with committing_engine.begin() as conn:
        for record in read_customers(EXAMPLE):
            customers.save_customer(conn, record)
    return committing_engine


def run(engine, output, claude=None, cslb_fake=None):
    """run_week for the sample week, with fake outside services. Returns {program: Outcome}."""
    services = {
        "collect": dict(
            today=TODAY,
            datasf_client=FakeDataSF().client(),
            cslb_client=(cslb_fake or FakeCSLB()).client(),
        ),
        "match": dict(today=TODAY),
        "label": dict(client=(claude or FakeClaude()).client()),
        "build_lists": dict(output=output),
    }
    programs = {
        name: partial(program, **services.get(name, {}))
        for name, program in scheduler.PROGRAMS.items()
    }
    return dict(scheduler.run_week(WEEK, engine=engine, programs=programs))


def recorded(engine):
    with engine.connect() as conn:
        return conn.execute(sa.select(runs.c.program, runs.c.status).order_by(runs.c.id)).all()


def lead_statuses(engine):
    with engine.connect() as conn:
        return Counter(conn.execute(sa.select(leads.c.status)).scalars())


def lead_rows(engine):
    with engine.connect() as conn:
        return conn.execute(sa.select(*LEAD_FIELDS).order_by(leads.c.id)).all()


def week_lists(engine):
    """{customer name: (list status, its leads' permit numbers in list order)}."""
    with engine.connect() as conn:
        week = list_store.week_lists(conn, WEEK.start)
        names = customers.customers_by_id(conn, [row.customer_id for row in week])
        permit_number = dict(conn.execute(sa.select(leads.c.id, leads.c.permit_number)).all())
        return {
            names[row.customer_id].name: (
                row.status,
                [permit_number[i] for i in list_store.list_lead_ids(conn, row.id)],
            )
            for row in week
        }


def csv_file(output, customer_name):
    """The rows of the CSV a customer receives."""
    stem = f"2026-09-20-{customer_name.lower().replace(' ', '-')}"
    with (output / "2026-09-20" / f"{stem}.csv").open(newline="") as file:
        return list(csv.DictReader(file))


def test_one_command_makes_a_list_and_files_for_each_customer(new_database, tmp_path):
    finished = run(new_database, tmp_path)

    assert list(finished) == list(scheduler.PROGRAMS)
    assert recorded(new_database) == [(name, "OK") for name in scheduler.PROGRAMS]
    # 121 Leads from match, 9 of them merged into others by enrich.
    assert lead_statuses(new_database) == {"Lead": 112, "Waiting": 5, "Excluded": 181}
    for lead in lead_rows(new_database):
        if lead.status == "Lead":
            assert lead.week == WEEK.start
            assert lead.address and lead.contractor_name and lead.contractor_phone
            assert lead.category and lead.summary

    lists = week_lists(new_database)
    assert set(lists) == RECEIVING
    assert len(lists["Example Any Leads"][1]) == 25
    for name, (status, permit_numbers) in lists.items():
        assert status == "Draft"
        rows = csv_file(tmp_path, name)
        assert list(rows[0]) == list(export.COLUMNS)  # government-record fields only (ADR-010)
        assert [row["Permit numbers"].split(", ")[0] for row in rows] == permit_numbers


def test_running_the_week_again_adds_nothing_and_changes_nothing(new_database, tmp_path):
    run(new_database, tmp_path)
    leads_before, lists_before = lead_rows(new_database), week_lists(new_database)

    # A different answer from Claude would show if any lead were labelled again.
    again = run(new_database, tmp_path, claude=FakeClaude(category="Other", summary="Changed."))

    assert again["collect"].counts["permit_rows_added"] == 0
    assert again["collect"].counts["contact_rows_added"] == 0
    assert again["label"].counts["to_label"] == 0
    assert lead_rows(new_database) == leads_before
    assert week_lists(new_database) == lists_before
    assert len(recorded(new_database)) == 2 * len(scheduler.PROGRAMS)


def test_while_claude_is_down_lists_are_still_built_and_the_next_run_adds_summaries(
    new_database, tmp_path
):
    down = run(new_database, tmp_path, claude=FakeClaude(status=529))

    assert recorded(new_database)[-2:] == [("label", "Flagged"), ("build_lists", "OK")]
    assert "Claude unavailable" in down["label"].flags[0]
    assert any("no category yet" in note for note in down["build_lists"].notes)
    rows = csv_file(tmp_path, "Example Any Leads")
    assert len(rows) == 25
    assert not any(row["Summary"] for row in rows)
    # A customer who filters by category only gets the leads the keyword rules labelled.
    tile_while_down = len(week_lists(new_database)["Example Tile Supply"][1])

    run(new_database, tmp_path)  # Claude is back

    assert recorded(new_database)[-2:] == [("label", "OK"), ("build_lists", "OK")]
    assert all(row["Summary"] for row in csv_file(tmp_path, "Example Any Leads"))
    assert len(week_lists(new_database)["Example Tile Supply"][1]) > tile_while_down


def test_on_a_new_database_nothing_runs_until_cslb_serves_its_file(new_database, tmp_path):
    # CSLB served an empty file early on 2026-10-01; with no snapshot stored, collect can't go on.
    empty = FakeCSLB(*[csv_response(b"")] * 3)
    with pytest.raises(CollectError, match="none is stored"):
        run(new_database, tmp_path, cslb_fake=empty)

    assert recorded(new_database) == [("collect", "Failed")]
    assert lead_statuses(new_database) == {}
    assert week_lists(new_database) == {}

    finished = run(new_database, tmp_path)  # CSLB is back

    assert finished["collect"].counts["permit_rows_added"] == 0  # kept from the failed run
    assert finished["collect"].counts["licenses_loaded"] == 212
    assert lead_statuses(new_database)["Lead"] == 112
    assert set(week_lists(new_database)) == RECEIVING
