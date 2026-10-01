from datetime import date

import sqlalchemy as sa

from fakes import FakeDataSF
from sitestart.core.models import contacts, permits
from sitestart.ingestion.backfill import backfill, months


def test_months_split_the_range_at_month_ends():
    assert list(months(date(2026, 8, 23), date(2026, 9, 26))) == [
        (date(2026, 8, 23), date(2026, 8, 31)),
        (date(2026, 9, 1), date(2026, 9, 26)),
    ]


def test_months_handles_a_year_end_and_a_single_day():
    assert list(months(date(2025, 12, 31), date(2026, 1, 1))) == [
        (date(2025, 12, 31), date(2025, 12, 31)),
        (date(2026, 1, 1), date(2026, 1, 1)),
    ]


def test_backfill_asks_for_each_month_and_stores_what_is_new(committing_engine):
    fake = FakeDataSF()  # serves the same sample week whatever month is asked for
    totals = backfill(
        date(2026, 8, 23), date(2026, 9, 26), engine=committing_engine, client=fake.client()
    )

    wheres = [r.url.params["$where"] for r in fake.requests_to("i98e-djp9")]
    assert wheres == [
        "issued_date >= '2026-08-23T00:00:00' AND issued_date < '2026-09-01T00:00:00'",
        "issued_date >= '2026-09-01T00:00:00' AND issued_date < '2026-09-27T00:00:00'",
    ]
    assert totals["permit_rows_pulled"] == 658
    assert totals["permit_rows_added"] == 329  # the second month's copy was already stored
    with committing_engine.connect() as conn:
        assert conn.execute(sa.select(sa.func.count()).select_from(permits)).scalar_one() == 329
        assert conn.execute(sa.select(sa.func.count()).select_from(contacts)).scalar_one() == 289


def test_running_the_backfill_again_adds_nothing(committing_engine):
    first = backfill(
        date(2026, 9, 20), date(2026, 9, 26), engine=committing_engine, client=FakeDataSF().client()
    )
    again = backfill(
        date(2026, 9, 20), date(2026, 9, 26), engine=committing_engine, client=FakeDataSF().client()
    )
    assert first["permit_rows_added"] == 329
    assert again["permit_rows_added"] == again["contact_rows_added"] == 0
