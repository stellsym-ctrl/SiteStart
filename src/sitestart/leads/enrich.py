"""Program: enrich (steps 7-8). Runs after match and before label (ADR-027).

For each Lead of the batch week: the job address, ZIP code and neighborhood from the permit;
the contractor's name, phone and type from the CSLB snapshot (ADR-021); and how many permits the
contractor had in the 52 weeks up to this one. Then merges a contractor's leads at the same
street address into one, valued at the sum of their values (ADR-025, ADR-026).
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal

from sqlalchemy.engine import Engine, Row

from sitestart.core.clock import Week
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.ingestion import repository as ingestion
from sitestart.leads import repository as leads
from sitestart.leads.repository import Enrichment

ACTIVITY_WEEKS = 52
GENERAL_CLASSIFICATIONS = frozenset({"A", "B", "B2"})  # ADR-021


@dataclass(frozen=True)
class Candidate:
    """A Lead as merging sees it."""

    permit_number: str
    license_number: str | None
    value: Decimal | None
    merged_permit_numbers: tuple[str, ...]
    street: tuple[str, ...] | None  # see street_key


@dataclass(frozen=True)
class Merge:
    keeper: str
    merged: tuple[str, ...]
    value: Decimal
    merged_permit_numbers: tuple[str, ...]


def run(week: Week, *, engine: Engine | None = None) -> Outcome:
    with transaction(engine) as conn:
        week_leads = leads.week_leads(conn, week.start)
        permits = ingestion.current_permits(conn, [lead.permit_number for lead in week_leads])
        numbers = sorted({lead.license_number for lead in week_leads if lead.license_number})
        licenses = ingestion.licenses(conn, numbers)
        first_week = Week(week.start - timedelta(weeks=ACTIVITY_WEEKS - 1))
        activity = ingestion.contractor_activity(conn, numbers, first_week.start, week.end)

        enrichments = [
            enrichment(lead, permits.get(lead.permit_number), licenses, activity)
            for lead in week_leads
        ]
        leads.save_enrichment(conn, enrichments)

        merges = plan_merges(
            Candidate(
                lead.permit_number,
                lead.license_number,
                lead.value,
                tuple(lead.merged_permit_numbers),
                street_key(permits.get(lead.permit_number)),
            )
            for lead in week_leads
        )
        for merge in merges:
            leads.merge_leads(
                conn, merge.keeper, merge.merged, merge.value, merge.merged_permit_numbers
            )

    merged_away = sum(len(m.merged) for m in merges)
    return Outcome(
        counts={
            "leads": len(week_leads) - merged_away,
            "merged_groups": len(merges),
            "merged_away": merged_away,
            "missing_phone": sum(
                1 for e in enrichments if e.contractor_phone is None and e.contractor_name
            ),
        },
        notes=[
            f"Merged into {m.keeper}: {', '.join(m.merged)} (value ${m.value:,.0f})" for m in merges
        ],
    )


def enrichment(
    lead: Row, permit: Row | None, licenses: dict[str, Row], activity: dict[str, int]
) -> Enrichment:
    record = licenses.get(lead.license_number) if lead.license_number else None
    return Enrichment(
        permit_number=lead.permit_number,
        address=format_address(permit) if permit else None,
        zipcode=permit.zipcode if permit else None,
        neighborhood=permit.neighborhood if permit else None,
        contractor_name=record.business_name if record else None,
        contractor_phone=record.phone if record else None,
        contractor_type=contractor_type(record.classifications) if record else None,
        activity=activity.get(lead.license_number, 0) if lead.license_number else None,
        issued_date=permit.issued_date.date() if permit and permit.issued_date else None,
    )


def format_address(permit: Row) -> str | None:
    """'1200 California St, Unit 24C' from the permit's street fields."""
    number = f"{permit.street_number or ''}{permit.street_number_suffix or ''}".strip()
    street = " ".join(
        part for part in (_street_name(permit.street_name), permit.street_suffix) if part
    )
    if not street:
        return None
    address = f"{number} {street}".strip()
    unit = f"{_unit(permit.unit)}{permit.unit_suffix or ''}".strip()
    return f"{address}, Unit {unit}" if unit else address


def street_key(permit: Row | None) -> tuple[str, ...] | None:
    """The part of an address that decides duplicates: number, name and suffix, no unit."""
    if permit is None or not permit.street_number or not permit.street_name:
        return None
    return (
        f"{permit.street_number}{permit.street_number_suffix or ''}".strip().lower(),
        _street_name(permit.street_name).lower(),
        (permit.street_suffix or "").strip().lower(),
    )


def contractor_type(classifications: Sequence[str]) -> str:
    """General for general engineering, building or remodeling licenses; Specialty otherwise."""
    return "General" if GENERAL_CLASSIFICATIONS & set(classifications) else "Specialty"


def plan_merges(candidates: Iterable[Candidate]) -> list[Merge]:
    """Groups a contractor's leads at the same street address; the highest value keeps the lead.

    Ties go to the lowest permit number, so the same input always gives the same result.
    """
    groups: dict[tuple, list[Candidate]] = defaultdict(list)
    for candidate in candidates:
        if candidate.license_number and candidate.street:
            groups[(candidate.license_number, candidate.street)].append(candidate)

    merges = []
    for group in groups.values():
        if len(group) < 2:
            continue
        ordered = sorted(group, key=lambda c: (-(c.value or 0), c.permit_number))
        keeper, others = ordered[0], ordered[1:]
        folded = set(keeper.merged_permit_numbers)
        for other in others:
            folded.add(other.permit_number)
            folded.update(other.merged_permit_numbers)
        merges.append(
            Merge(
                keeper=keeper.permit_number,
                merged=tuple(o.permit_number for o in others),
                value=sum((c.value or Decimal(0) for c in group), Decimal(0)),
                merged_permit_numbers=tuple(sorted(folded)),
            )
        )
    return sorted(merges, key=lambda m: m.keeper)


def _street_name(name: str | None) -> str:
    """DataSF pads numbered streets: '09th' is 9th Avenue."""
    return re.sub(r"^0+(?=\d)", "", (name or "").strip())


def _unit(unit: str | None) -> str:
    """DataSF uses '0' for no unit."""
    text = (unit or "").strip()
    return "" if text == "0" else text
