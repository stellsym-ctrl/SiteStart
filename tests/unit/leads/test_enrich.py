"""The enrich program end to end on the saved sample week, in a real database."""

from datetime import date

import pytest
import sqlalchemy as sa

from fakes import sample_contacts, sample_licenses, sample_permits
from sitestart.core.clock import Week
from sitestart.core.models import leads
from sitestart.ingestion import repository as ingestion
from sitestart.leads import enrich, match

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)


@pytest.fixture
def matched_week(committing_engine):
    """The sample week stored as collect would, then run through match: 121 Leads."""
    with committing_engine.begin() as conn:
        ingestion.add_permits(conn, sample_permits())
        ingestion.add_contacts(conn, sample_contacts())
        ingestion.replace_contractors(conn, sample_licenses(), TODAY)
    match.run(WEEK, engine=committing_engine, today=TODAY)
    return committing_engine


def rows(engine, status=None):
    statement = sa.select(leads)
    if status:
        statement = statement.where(leads.c.status == status)
    with engine.connect() as conn:
        return {row.permit_number: row for row in conn.execute(statement)}


def test_duplicates_merge_and_every_lead_is_filled_in(matched_week):
    outcome = enrich.run(WEEK, engine=matched_week)

    assert outcome.counts == {
        "leads": 112,
        "merged_groups": 6,
        "merged_away": 9,
        "missing_phone": 0,
    }
    remaining = rows(matched_week, "Lead").values()
    assert len(remaining) == 112
    for lead in remaining:
        assert lead.address and lead.zipcode and lead.neighborhood
        assert lead.contractor_name and lead.contractor_phone
        assert lead.contractor_type in {"General", "Specialty"}
        assert lead.activity >= 1  # the lead itself counts
        assert lead.issued_date is not None


def test_a_merged_group_sums_its_value_and_lists_its_permits(matched_week):
    enrich.run(WEEK, engine=matched_week)
    everything = rows(matched_week)
    keeper = everything["202608257102"]  # three permits at 201 Post St
    assert keeper.status == "Lead"
    assert keeper.value == 900000
    assert keeper.merged_permit_numbers == ["202608267187", "202608267190"]
    for merged in keeper.merged_permit_numbers:
        assert (everything[merged].status, everything[merged].reason) == (
            "Excluded",
            "merged into 202608257102",
        )


def test_the_run_output_names_each_merge(matched_week):
    outcome = enrich.run(WEEK, engine=matched_week)
    assert "Merged into 202608257102: 202608267187, 202608267190 (value $900,000)" in outcome.notes


def test_running_enrich_again_changes_nothing(matched_week):
    enrich.run(WEEK, engine=matched_week)
    before = rows(matched_week)
    outcome = enrich.run(WEEK, engine=matched_week)
    assert outcome.counts["merged_groups"] == 0
    after = rows(matched_week)
    assert {n: (r.status, r.value) for n, r in after.items()} == {
        n: (r.status, r.value) for n, r in before.items()
    }


def test_a_week_with_no_leads_does_nothing(committing_engine):
    assert enrich.run(WEEK, engine=committing_engine).counts["leads"] == 0


# --- contractor activity ---------------------------------------------------------------------


def test_activity_counts_each_permit_once_and_ignores_zero_padding(matched_week):
    with matched_week.connect() as conn:
        counts = ingestion.contractor_activity(conn, ["92", "000092"], WEEK.start, WEEK.end)
    assert counts["92"] >= 1  # Swinerton is written 000092 in the contacts


def test_activity_only_counts_permits_issued_in_the_window(matched_week):
    with matched_week.connect() as conn:
        lead = next(iter(rows(matched_week, "Lead").values()))
        before = ingestion.contractor_activity(
            conn, [lead.license_number], date(2026, 1, 1), date(2026, 9, 19)
        )
    assert before == {}
