from datetime import UTC, date, datetime, timedelta

import pytest

from sitestart.core.clock import PACIFIC, Week, at, to_pacific

# Sun Sep 27 - Sat Oct 3, 2026
WEEK = Week(date(2026, 9, 27))


def test_week_runs_sunday_to_saturday():
    assert WEEK.end == date(2026, 10, 3)
    assert WEEK.day(1) == date(2026, 9, 28)  # Monday
    assert str(WEEK) == "2026-09-27 to 2026-10-03"


def test_week_must_start_on_a_sunday():
    with pytest.raises(ValueError):
        Week(date(2026, 9, 28))


@pytest.mark.parametrize("offset", range(7))
def test_every_day_belongs_to_its_week(offset):
    day = WEEK.start + timedelta(days=offset)
    assert Week.containing(day) == WEEK
    assert day in WEEK


def test_neighbouring_days_belong_to_neighbouring_weeks():
    assert Week.containing(date(2026, 9, 26)) == WEEK.previous()
    assert Week.containing(date(2026, 10, 4)) == WEEK.next()
    assert date(2026, 10, 4) not in WEEK


def test_containing_rejects_datetimes():
    with pytest.raises(TypeError):
        Week.containing(datetime(2026, 9, 30, 12, tzinfo=PACIFIC))


def test_sunday_run_collects_the_week_just_ended():
    assert Week.just_ended(at(date(2026, 10, 4), 5)) == WEEK


def test_saturday_night_is_still_inside_the_week():
    assert Week.just_ended(at(date(2026, 10, 3), 23, 59)) == WEEK.previous()


def test_just_ended_uses_pacific_date_not_utc_date():
    # 06:30 UTC on Sunday Oct 4 is 23:30 Saturday Oct 3 in San Francisco.
    assert Week.just_ended(datetime(2026, 10, 4, 6, 30, tzinfo=UTC)) == WEEK.previous()
    # 12:00 UTC on Sunday Oct 4 is 05:00 Sunday.
    assert Week.just_ended(datetime(2026, 10, 4, 12, 0, tzinfo=UTC)) == WEEK


def test_naive_datetimes_are_rejected():
    with pytest.raises(ValueError):
        to_pacific(datetime(2026, 10, 4, 5))


@pytest.mark.parametrize(
    ("day", "utc_offset_hours"),
    [
        (date(2026, 10, 25), -7),  # last Sunday of daylight saving time
        (date(2026, 11, 1), -8),  # daylight saving ends at 2 a.m. this Sunday
        (date(2027, 3, 14), -7),  # daylight saving starts at 2 a.m. this Sunday
    ],
)
def test_5am_sunday_has_the_right_offset_across_daylight_saving(day, utc_offset_hours):
    five_am = at(day, 5)
    assert five_am.utcoffset() == timedelta(hours=utc_offset_hours)
    assert to_pacific(five_am.astimezone(UTC)).hour == 5
