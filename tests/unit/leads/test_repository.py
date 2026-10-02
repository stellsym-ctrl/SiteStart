from dataclasses import replace
from datetime import date
from decimal import Decimal

import sqlalchemy as sa

from sitestart.core.models import leads
from sitestart.leads import repository
from sitestart.leads.repository import Evaluation

WEEK = date(2026, 9, 20)
NEXT_WEEK = date(2026, 9, 27)


def stored(conn, permit_number):
    return conn.execute(sa.select(leads).where(leads.c.permit_number == permit_number)).one()


def test_new_evaluations_are_saved(conn):
    written = repository.save_evaluations(
        conn,
        [
            Evaluation("A", WEEK, "Lead", None, "123456", Decimal("100000")),
            Evaluation("B", WEEK, "Excluded", "owner-builder", None, Decimal("50000")),
        ],
    )
    assert written == 2
    assert repository.statuses(conn, ["A", "B", "C"]) == {"A": "Lead", "B": "Excluded"}
    assert stored(conn, "A").value == Decimal("100000")


def test_waiting_and_hold_permits_are_open(conn):
    repository.save_evaluations(
        conn,
        [
            Evaluation("A", WEEK, "Waiting", "no contractor yet"),
            Evaluation("B", WEEK, "Hold", "license not in CSLB", "999999"),
            Evaluation("C", WEEK, "Lead"),
        ],
    )
    assert repository.open_permit_numbers(conn) == ["A", "B"]


def test_a_waiting_permit_can_become_a_lead_in_a_later_week(conn):
    repository.save_evaluations(conn, [Evaluation("A", WEEK, "Waiting", "no contractor yet")])
    written = repository.save_evaluations(
        conn, [Evaluation("A", NEXT_WEEK, "Lead", None, "123456", Decimal("100000"))]
    )
    assert written == 1
    lead = stored(conn, "A")
    assert (lead.status, lead.reason, lead.week) == ("Lead", None, NEXT_WEEK)


def test_lead_and_excluded_are_never_changed(conn):
    repository.save_evaluations(
        conn,
        [
            Evaluation("A", WEEK, "Lead", None, "123456", Decimal("100000")),
            Evaluation("B", WEEK, "Excluded", "owner-builder"),
        ],
    )
    written = repository.save_evaluations(
        conn,
        [
            Evaluation("A", NEXT_WEEK, "Excluded", "status cancelled"),
            Evaluation("B", NEXT_WEEK, "Lead", None, "123456"),
        ],
    )
    assert written == 0
    assert (stored(conn, "A").status, stored(conn, "A").week) == ("Lead", WEEK)
    assert stored(conn, "B").status == "Excluded"


# --- enrich ----------------------------------------------------------------------------------


def test_enrichment_is_stored_on_leads_only(conn):
    repository.save_evaluations(
        conn, [Evaluation("A", WEEK, "Lead", None, "1"), Evaluation("B", WEEK, "Excluded", "x")]
    )
    filled = repository.Enrichment(
        "A", "1 Main St", "94110", "Mission", "ACME", "(415) 555 0100", "General", 4
    )
    updated = repository.save_enrichment(conn, [filled, replace(filled, permit_number="B")])
    assert updated == 1
    lead = stored(conn, "A")
    assert (lead.address, lead.contractor_type, lead.activity) == ("1 Main St", "General", 4)
    assert stored(conn, "B").address is None


def test_week_leads_lists_only_that_weeks_leads(conn):
    repository.save_evaluations(
        conn,
        [
            Evaluation("A", WEEK, "Lead"),
            Evaluation("B", NEXT_WEEK, "Lead"),
            Evaluation("C", WEEK, "Waiting"),
        ],
    )
    assert [row.permit_number for row in repository.week_leads(conn, WEEK)] == ["A"]


def test_merging_folds_duplicates_into_the_keeper(conn):
    repository.save_evaluations(
        conn,
        [
            Evaluation("A", WEEK, "Lead", None, "1", Decimal("300000")),
            Evaluation("B", WEEK, "Lead", None, "1", Decimal("500000")),
        ],
    )
    repository.merge_leads(conn, "B", ["A"], Decimal("800000"), ["A"])
    keeper, merged = stored(conn, "B"), stored(conn, "A")
    assert (keeper.status, keeper.value, keeper.merged_permit_numbers) == ("Lead", 800000, ["A"])
    assert (merged.status, merged.reason) == ("Excluded", "merged into B")
