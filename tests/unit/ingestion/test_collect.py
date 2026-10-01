from datetime import date, timedelta

import httpx2
import pytest
import sqlalchemy as sa

from fakes import FakeCSLB, FakeDataSF, csv_response, sample_licenses
from sitestart.core.clock import Week
from sitestart.core.models import contacts, contractors, permits
from sitestart.ingestion import collect, repository
from sitestart.integrations import cslb, datasf

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)


@pytest.fixture(autouse=True)
def fast_fakes(monkeypatch):
    """The saved CSLB sample is small, and retries shouldn't wait."""
    monkeypatch.setattr(cslb, "MIN_DOWNLOAD_BYTES", 1000)
    monkeypatch.setattr(cslb.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(datasf.time, "sleep", lambda seconds: None)


def run(engine, datasf_fake=None, cslb_fake=None, today=TODAY):
    return collect.run(
        WEEK,
        engine=engine,
        today=today,
        datasf_client=(datasf_fake or FakeDataSF()).client(),
        cslb_client=(cslb_fake or FakeCSLB()).client(),
    )


def count(engine, table):
    with engine.connect() as conn:
        return conn.execute(sa.select(sa.func.count()).select_from(table)).scalar_one()


def snapshot_date(engine):
    with engine.connect() as conn:
        return repository.contractors_list_date(conn)


def store_snapshot(engine, list_date):
    with engine.begin() as conn:
        repository.replace_contractors(conn, sample_licenses(), list_date)


CSLB_DOWN = [httpx2.Response(503)] * 3


# --- a normal run ----------------------------------------------------------------------------


def test_first_run_stores_permits_contacts_and_licenses(committing_engine):
    outcome = run(committing_engine)
    assert outcome.status == "OK"
    assert outcome.counts == {
        "permit_rows_pulled": 329,
        "permit_rows_added": 329,
        "contact_rows_pulled": 289,
        "contact_rows_added": 289,
        "licenses_loaded": 212,
    }
    assert count(committing_engine, permits) == 329
    assert count(committing_engine, contacts) == 289
    assert count(committing_engine, contractors) == 212
    assert snapshot_date(committing_engine) == TODAY


def test_permits_are_pulled_for_the_batch_week_and_the_4_weeks_before(committing_engine):
    fake = FakeDataSF()
    run(committing_engine, datasf_fake=fake)
    (request,) = fake.requests_to(datasf.PERMITS)
    assert request.url.params["$where"] == (
        "issued_date >= '2026-08-23T00:00:00' AND issued_date < '2026-09-27T00:00:00'"
    )


def test_a_second_run_adds_nothing_new(committing_engine):
    run(committing_engine)
    outcome = run(committing_engine)
    assert outcome.status == "OK"
    assert outcome.counts["permit_rows_added"] == 0
    assert outcome.counts["contact_rows_added"] == 0
    assert count(committing_engine, permits) == 329


def test_a_missing_datasf_column_stops_the_run_before_anything_is_stored(committing_engine):
    with pytest.raises(collect.CollectError, match="i98e-djp9.revised_cost"):
        run(committing_engine, datasf_fake=FakeDataSF(missing_columns={"revised_cost"}))
    assert count(committing_engine, permits) == 0


# --- CSLB failures (ADR-023) -----------------------------------------------------------------


@pytest.mark.parametrize("age_in_days", [1, 14])
def test_a_cslb_outage_keeps_a_recent_snapshot_and_flags_the_run(committing_engine, age_in_days):
    kept_from = TODAY - timedelta(days=age_in_days)
    store_snapshot(committing_engine, kept_from)

    outcome = run(committing_engine, cslb_fake=FakeCSLB(*CSLB_DOWN))

    assert outcome.status == "Flagged"
    (flag,) = outcome.flags
    assert f"snapshot from {kept_from} was kept" in flag
    assert outcome.counts["licenses_loaded"] == 0
    assert snapshot_date(committing_engine) == kept_from
    assert count(committing_engine, contractors) == 212
    assert count(committing_engine, permits) == 329  # the DataSF part still finished


def test_a_cslb_outage_with_a_snapshot_over_14_days_old_fails(committing_engine):
    store_snapshot(committing_engine, TODAY - timedelta(days=15))
    with pytest.raises(collect.CollectError, match="no snapshot is recent enough"):
        run(committing_engine, cslb_fake=FakeCSLB(*CSLB_DOWN))


def test_a_cslb_outage_with_no_snapshot_fails(committing_engine):
    with pytest.raises(collect.CollectError, match="none is stored"):
        run(committing_engine, cslb_fake=FakeCSLB(*CSLB_DOWN))


def test_a_changed_cslb_file_is_rolled_back_and_the_snapshot_kept(committing_engine):
    kept_from = TODAY - timedelta(days=7)
    store_snapshot(committing_engine, kept_from)
    wrong_columns = b"License,Name\n" + b"123456,ACME INC\n" * 100

    outcome = run(committing_engine, cslb_fake=FakeCSLB(csv_response(wrong_columns)))

    assert outcome.status == "Flagged"
    assert "missing columns" in outcome.flags[0]
    assert snapshot_date(committing_engine) == kept_from
    assert count(committing_engine, contractors) == 212
