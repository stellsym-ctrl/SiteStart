"""The match program end to end on the saved sample week, in a real database."""

from dataclasses import replace
from datetime import date, datetime

import pytest
import sqlalchemy as sa

from fakes import sample_contacts, sample_licenses, sample_permits
from sitestart.core import settings_store
from sitestart.core.clock import Week
from sitestart.core.models import leads
from sitestart.ingestion import repository as ingestion
from sitestart.leads import match

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)


@pytest.fixture
def stored_week(committing_engine):
    """The sample week's permits, contacts and CSLB licenses, as collect would store them."""
    with committing_engine.begin() as conn:
        ingestion.add_permits(conn, sample_permits())
        ingestion.add_contacts(conn, sample_contacts())
        ingestion.replace_contractors(conn, sample_licenses(), TODAY)
    return committing_engine


def run(engine, week=WEEK):
    return match.run(week, engine=engine, today=TODAY)


def lead_rows(engine):
    with engine.connect() as conn:
        return {row.permit_number: row for row in conn.execute(sa.select(leads))}


def test_every_permit_of_the_week_gets_a_status(stored_week):
    outcome = run(stored_week)
    assert outcome.counts["new_permits"] == 298
    assert outcome.counts["rechecked"] == 0
    statuses = {key: outcome.counts[key] for key in ("Lead", "Waiting", "Hold", "Excluded")}
    assert sum(statuses.values()) == 298
    assert statuses == {"Lead": 121, "Waiting": 5, "Hold": 0, "Excluded": 172}
    assert len(lead_rows(stored_week)) == 298


def test_excluded_permits_keep_their_reason(stored_week):
    run(stored_week)
    reasons = {row.reason for row in lead_rows(stored_week).values() if row.status == "Excluded"}
    assert {"value under $25,000", "owner-builder", "status complete"} <= reasons


def test_swinertons_zero_padded_license_makes_a_lead(stored_week):
    run(stored_week)
    swinerton = [row for row in lead_rows(stored_week).values() if row.license_number == "92"]
    assert swinerton
    assert {row.status for row in swinerton} == {"Lead"}


def test_running_again_only_rechecks_open_permits(stored_week):
    first = run(stored_week)
    again = run(stored_week)
    assert again.counts["new_permits"] == 0
    assert again.counts["rechecked"] == first.counts["Waiting"] + first.counts["Hold"]
    assert again.counts["Lead"] == 0  # nothing open could change without new data


def test_a_waiting_permit_becomes_a_lead_when_its_contractor_appears(stored_week):
    run(stored_week)
    waiting = next(row for row in lead_rows(stored_week).values() if row.status == "Waiting")
    a_lead = next(row for row in lead_rows(stored_week).values() if row.status == "Lead")
    contractor = next(c for c in sample_contacts() if c.license1 == a_lead.license_number)
    with stored_week.begin() as conn:
        ingestion.add_contacts(
            conn,
            [replace(contractor, permit_number=waiting.permit_number, contact_id=999999999)],
        )

    outcome = run(stored_week, WEEK.next())

    assert outcome.counts["rechecked"] == 5
    now = lead_rows(stored_week)[waiting.permit_number]
    assert (now.status, now.week) == ("Lead", WEEK.next().start)  # joins the later week's lists


def test_a_permit_still_waiting_after_4_weeks_is_excluded(stored_week):
    run(stored_week)
    four_weeks_later = Week(date(2026, 10, 18))
    outcome = run(stored_week, four_weeks_later)
    assert outcome.counts["Waiting"] == 0
    reasons = {row.reason for row in lead_rows(stored_week).values()}
    assert "no contractor after 4 weeks" in reasons


def test_a_lead_stays_a_lead_when_the_city_later_cancels_the_permit(stored_week):
    run(stored_week)
    lead = next(row for row in lead_rows(stored_week).values() if row.status == "Lead")
    permit = next(p for p in sample_permits() if p.permit_number == lead.permit_number)
    with stored_week.begin() as conn:
        cancelled = replace(permit, status="cancelled", data_as_of=datetime(2026, 10, 2))
        ingestion.add_permits(conn, [cancelled])
    run(stored_week)
    assert lead_rows(stored_week)[lead.permit_number].status == "Lead"


def test_a_contractor_missing_from_cslb_goes_on_hold_and_is_listed(stored_week):
    run(stored_week)
    waiting = next(row for row in lead_rows(stored_week).values() if row.status == "Waiting")
    unknown = replace(
        sample_contacts()[0],
        permit_number=waiting.permit_number,
        license1="7777777",
        contact_id=888888888,
    )
    with stored_week.begin() as conn:
        ingestion.add_contacts(conn, [unknown])

    outcome = run(stored_week, WEEK.next())

    held = lead_rows(stored_week)[waiting.permit_number]
    assert (held.status, held.reason) == ("Hold", "license not in CSLB")
    assert outcome.notes == [
        f"Hold: permit {waiting.permit_number}, license 7777777 (license not in CSLB)"
    ]


def test_the_minimum_value_comes_from_settings(stored_week):
    with stored_week.begin() as conn:
        settings_store.save(conn, settings_store.DEFAULT_MINIMUM_VALUE, 100000)
    assert run(stored_week).counts["Lead"] < 121


def test_without_a_cslb_snapshot_match_refuses_to_run(committing_engine):
    with committing_engine.begin() as conn:
        ingestion.add_permits(conn, sample_permits())
    with pytest.raises(match.MatchError, match="no CSLB snapshot"):
        run(committing_engine)
