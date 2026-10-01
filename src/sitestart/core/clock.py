"""Pacific time and week boundaries.

Everything the business schedules is in Pacific time (ADR-004), and a batch week runs Sunday to
Saturday (ADR-011). Code that depends on the time takes a `now` argument so tests can fix it.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PACIFIC = ZoneInfo("America/Los_Angeles")


def now() -> datetime:
    """The current time in Pacific time."""
    return datetime.now(PACIFIC)


def to_pacific(moment: datetime) -> datetime:
    if moment.tzinfo is None:
        raise ValueError(f"{moment} has no time zone, so its Pacific time is unknown")
    return moment.astimezone(PACIFIC)


def at(day: date, hour: int, minute: int = 0) -> datetime:
    """A wall-clock time in Pacific time on `day`, with the right offset for daylight saving."""
    return datetime(day.year, day.month, day.day, hour, minute, tzinfo=PACIFIC)


@dataclass(frozen=True, order=True)
class Week:
    """A Sunday-to-Saturday week, identified by its Sunday."""

    start: date

    def __post_init__(self) -> None:
        if isinstance(self.start, datetime) or self.start.weekday() != 6:
            raise ValueError(f"A week starts on a Sunday date, not {self.start!r}")

    @classmethod
    def containing(cls, day: date) -> "Week":
        if isinstance(day, datetime):
            raise TypeError("Pass a date; convert datetimes with to_pacific(...).date() first")
        return cls(day - timedelta(days=(day.weekday() + 1) % 7))

    @classmethod
    def just_ended(cls, moment: datetime) -> "Week":
        """The latest week whose Saturday is over at `moment`: the week a Sunday run collects."""
        return cls.containing(to_pacific(moment).date()).previous()

    @property
    def end(self) -> date:
        """The Saturday."""
        return self.start + timedelta(days=6)

    def previous(self) -> "Week":
        return Week(self.start - timedelta(days=7))

    def next(self) -> "Week":
        return Week(self.start + timedelta(days=7))

    def day(self, offset: int) -> date:
        """The date `offset` days after the Sunday: 0 is Sunday, 1 is Monday, 6 is Saturday."""
        return self.start + timedelta(days=offset)

    def __contains__(self, day: date) -> bool:
        return self.start <= day <= self.end

    def __str__(self) -> str:
        return f"{self.start.isoformat()} to {self.end.isoformat()}"
