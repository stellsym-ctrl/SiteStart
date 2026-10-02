"""The label program end to end on the saved sample week, with a fake Claude."""

from datetime import date

import pytest
import sqlalchemy as sa

from fakes import FakeClaude, sample_contacts, sample_licenses, sample_permits
from sitestart.core import settings_store
from sitestart.core.clock import Week
from sitestart.core.config import MissingSetting
from sitestart.core.models import label_examples, leads
from sitestart.ingestion import repository as ingestion
from sitestart.integrations import claude
from sitestart.leads import enrich, label, match
from sitestart.leads.label_rules import rule_category

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)


@pytest.fixture
def enriched_week(committing_engine):
    """The sample week after match and enrich: 112 Leads waiting for labels."""
    with committing_engine.begin() as conn:
        ingestion.add_permits(conn, sample_permits())
        ingestion.add_contacts(conn, sample_contacts())
        ingestion.replace_contractors(conn, sample_licenses(), TODAY)
    match.run(WEEK, engine=committing_engine, today=TODAY)
    enrich.run(WEEK, engine=committing_engine)
    return committing_engine


def week_leads(engine):
    statement = sa.select(leads).where(leads.c.status == "Lead", leads.c.week == WEEK.start)
    with engine.connect() as conn:
        return list(conn.execute(statement))


def run(engine, fake):
    return label.run(WEEK, engine=engine, client=fake.client())


def test_every_lead_gets_a_category_and_summary(enriched_week):
    fake = FakeClaude(category="Interior remodel", summary="Remodel the unit.")
    outcome = run(enriched_week, fake)

    assert outcome.status == "OK"
    assert outcome.counts["to_label"] == 112
    assert outcome.counts["by_rules"] + outcome.counts["by_claude"] == 112
    assert outcome.counts["summaries"] == 112
    assert outcome.counts["waiting_for_claude"] == 0
    assert len(fake.bodies) == 112  # one request per lead, for the summary at least
    for lead in week_leads(enriched_week):
        assert lead.summary == "Remodel the unit."
        assert lead.category in settings_store.DRAFT_CATEGORIES + ["Other"]


def test_rules_decide_the_category_where_they_match(enriched_week):
    run(enriched_week, FakeClaude(category="Other"))  # Claude always answers Other
    stored = week_leads(enriched_week)
    with enriched_week.connect() as conn:
        permits = ingestion.current_permits(conn, [lead.permit_number for lead in stored])
    categories = [*settings_store.DRAFT_CATEGORIES, "Other"]
    for lead in stored:
        permit = permits[lead.permit_number]
        by_rule = rule_category(permit.description, permit.reroof, categories)
        if by_rule:
            assert (lead.label_source, lead.category) == ("rules", by_rule)
        else:
            assert (lead.label_source, lead.category) == ("claude", "Other")
    assert sum(1 for lead in stored if lead.label_source == "rules") > 50


def test_running_again_labels_nothing_new(enriched_week):
    run(enriched_week, FakeClaude())
    fake = FakeClaude()
    assert run(enriched_week, fake).counts["to_label"] == 0
    assert fake.bodies == []


def test_when_claude_is_down_rule_categories_are_kept_and_the_run_is_flagged(enriched_week):
    outcome = run(enriched_week, FakeClaude(status=529))

    assert outcome.status == "Flagged"
    assert "Claude unavailable" in outcome.flags[0]
    assert outcome.counts["waiting_for_claude"] == 112
    stored = week_leads(enriched_week)
    assert all(lead.summary is None for lead in stored)
    assert sum(1 for lead in stored if lead.label_source == "rules") == outcome.counts["by_rules"]

    finished = run(enriched_week, FakeClaude())
    assert (finished.status, finished.counts["to_label"]) == ("OK", 112)
    assert all(lead.summary for lead in week_leads(enriched_week))


def test_claude_stops_being_asked_after_it_is_found_unavailable(enriched_week):
    fake = FakeClaude(status=529)
    run(enriched_week, fake)
    assert len(fake.bodies) == 1


def test_without_an_api_key_the_run_is_flagged(enriched_week, monkeypatch):
    def no_key():
        raise MissingSetting("ANTHROPIC_API_KEY is not set.")

    monkeypatch.setattr(claude, "make_client", no_key)
    outcome = label.run(WEEK, engine=enriched_week)
    assert "ANTHROPIC_API_KEY" in outcome.flags[0]
    assert outcome.counts["by_rules"] > 0


def test_a_refusal_is_labelled_without_a_summary_and_not_retried(enriched_week):
    outcome = run(enriched_week, FakeClaude(refuse=True))
    assert any("declined" in flag for flag in outcome.flags)
    assert all(lead.summary == "" for lead in week_leads(enriched_week))
    assert run(enriched_week, FakeClaude()).counts["to_label"] == 0


def test_your_corrections_are_shown_to_claude(enriched_week):
    with enriched_week.begin() as conn:
        conn.execute(
            sa.insert(label_examples).values(
                description="new kitchen cabinets",
                category="Kitchen or bath remodel",
                summary="New cabinets.",
            )
        )
    fake = FakeClaude()
    run(enriched_week, fake)
    assert "<description>new kitchen cabinets</description>" in fake.bodies[0]["system"][0]["text"]


def test_without_categories_label_refuses_to_run(enriched_week):
    with enriched_week.begin() as conn:
        settings_store.save(conn, settings_store.CATEGORIES, [])
    with pytest.raises(label.LabelError, match="No categories"):
        run(enriched_week, FakeClaude())
