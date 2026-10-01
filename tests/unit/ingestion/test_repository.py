from dataclasses import replace
from datetime import date, datetime

import pytest
import sqlalchemy as sa

from fakes import sample_contacts, sample_licenses, sample_permits
from sitestart.core.models import contacts, contractors, permits
from sitestart.ingestion import repository

WEEK = (date(2026, 9, 20), date(2026, 9, 26))


def count(conn, table):
    return conn.execute(sa.select(sa.func.count()).select_from(table)).scalar_one()


# --- appending -------------------------------------------------------------------------------


def test_permits_are_appended_once_per_version(conn):
    rows = sample_permits()
    assert repository.add_permits(conn, rows) == 329
    assert repository.add_permits(conn, rows) == 0
    assert count(conn, permits) == 329


def test_a_changed_permit_is_appended_as_a_new_version(conn):
    rows = sample_permits()
    repository.add_permits(conn, rows)
    newer = replace(rows[0], status="cancelled", data_as_of=datetime(2026, 10, 2, 1, 5))
    assert repository.add_permits(conn, [newer]) == 1
    assert count(conn, permits) == 330


def test_large_batches_are_split_into_several_inserts(conn, monkeypatch):
    monkeypatch.setattr(repository, "ROWS_PER_INSERT", 50)
    assert repository.add_permits(conn, sample_permits()) == 329


def test_contacts_are_appended_once_per_version(conn):
    rows = sample_contacts()
    assert repository.add_contacts(conn, rows) == len(rows) == 289
    assert repository.add_contacts(conn, rows) == 0
    assert count(conn, contacts) == 289


def test_contacts_sharing_a_datasf_id_are_kept_apart(conn):
    first = sample_contacts()[0]
    other = replace(first, pts_agent_id=first.pts_agent_id + 1)
    assert repository.add_contacts(conn, [first, other]) == 2


# --- current versions ------------------------------------------------------------------------


def test_current_permits_issued_returns_one_primary_row_per_permit(conn):
    repository.add_permits(conn, sample_permits())
    current = repository.current_permits_issued(conn, *WEEK)
    assert len(current) == 298
    assert all(row.primary_address for row in current)


def test_the_newest_version_is_current(conn):
    rows = sample_permits()
    repository.add_permits(conn, rows)
    primary = next(r for r in rows if r.primary_address)
    newer = replace(primary, status="cancelled", data_as_of=datetime(2026, 10, 2, 1, 5))
    repository.add_permits(conn, [newer])

    issued = {r.permit_number: r for r in repository.current_permits_issued(conn, *WEEK)}
    by_number = repository.current_permits(conn, [primary.permit_number])
    assert issued[primary.permit_number].status == "cancelled"
    assert by_number[primary.permit_number].status == "cancelled"


def test_a_secondary_address_is_never_the_current_version(conn):
    rows = sample_permits()
    repository.add_permits(conn, rows)
    secondary = next(r for r in rows if not r.primary_address)
    newer_secondary = replace(secondary, data_as_of=datetime(2026, 12, 1))
    repository.add_permits(conn, [newer_secondary])
    current = repository.current_permits(conn, [secondary.permit_number])[secondary.permit_number]
    assert current.primary_address
    assert current.record_id != secondary.record_id


def test_a_permit_whose_newest_version_left_the_range_is_not_listed(conn):
    rows = sample_permits()
    repository.add_permits(conn, rows)
    primary = next(r for r in rows if r.primary_address)
    moved = replace(primary, issued_date=datetime(2026, 10, 5, 9), data_as_of=datetime(2026, 10, 6))
    repository.add_permits(conn, [moved])
    numbers = {r.permit_number for r in repository.current_permits_issued(conn, *WEEK)}
    assert primary.permit_number not in numbers


def test_current_permits_skips_numbers_not_stored(conn):
    repository.add_permits(conn, sample_permits())
    assert repository.current_permits(conn, ["does-not-exist"]) == {}


def test_current_contractor_contacts_groups_newest_versions_by_permit(conn):
    rows = sample_contacts()
    repository.add_contacts(conn, rows)
    first = rows[0]
    renamed = replace(first, firm_name="Renamed Inc", data_as_of=datetime(2026, 10, 2))
    repository.add_contacts(conn, [renamed])

    current = repository.current_contractor_contacts(conn, [first.permit_number])
    on_permit = current[first.permit_number]
    same_contact = [
        c
        for c in on_permit
        if (c.contact_id, c.pts_agent_id) == (first.contact_id, first.pts_agent_id)
    ]
    assert [c.firm_name for c in same_contact] == ["Renamed Inc"]
    assert len(on_permit) == sum(1 for r in rows if r.permit_number == first.permit_number)


# --- contractors -----------------------------------------------------------------------------


def test_replace_contractors_loads_every_license_with_its_date(conn):
    loaded = repository.replace_contractors(conn, sample_licenses(), date(2026, 9, 30))
    assert loaded == count(conn, contractors) == 211
    assert repository.contractors_list_date(conn) == date(2026, 9, 30)


def test_replace_contractors_drops_licenses_missing_from_the_new_file(conn):
    licenses = sample_licenses()
    repository.replace_contractors(conn, licenses, date(2026, 9, 23))
    repository.replace_contractors(conn, licenses[:10], date(2026, 9, 30))
    assert count(conn, contractors) == 10
    assert repository.contractors_list_date(conn) == date(2026, 9, 30)


def test_licenses_round_trip_with_their_classifications(conn):
    licenses = sample_licenses()
    repository.replace_contractors(conn, licenses, date(2026, 9, 30))
    with_classes = next(row for row in licenses if len(row.classifications) > 1)
    stored = repository.licenses(conn, [with_classes.license_number, "000000"])
    assert set(stored) == {with_classes.license_number}
    record = stored[with_classes.license_number]
    assert record.classifications == with_classes.classifications
    assert record.expiration_date == with_classes.expiration_date
    assert record.business_name == with_classes.business_name


def test_no_snapshot_means_no_list_date(conn):
    assert repository.contractors_list_date(conn) is None


def test_a_failed_replace_leaves_the_old_snapshot(engine):
    licenses = sample_licenses()
    with engine.begin() as conn:
        repository.replace_contractors(conn, licenses, date(2026, 9, 23))

    def broken_download():
        yield from licenses[:5]
        raise RuntimeError("download cut off")

    try:
        with pytest.raises(RuntimeError), engine.begin() as conn:
            repository.replace_contractors(conn, broken_download(), date(2026, 9, 30))
        with engine.connect() as conn:
            assert count(conn, contractors) == 211
            assert repository.contractors_list_date(conn) == date(2026, 9, 23)
    finally:
        with engine.begin() as conn:
            conn.execute(sa.text("TRUNCATE contractors"))
