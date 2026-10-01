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
