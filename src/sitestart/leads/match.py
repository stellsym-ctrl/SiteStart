"""Program: match (steps 4-5).

Gives each permit a status, Lead, Waiting, Hold or Excluded, with the reason. Evaluates the batch
week's new permits plus every permit still Waiting or Hold; Lead and Excluded are final (ADR-024).

A permit is a Lead when its status is issued or reinstated (ADR-017), its value is at least the
default minimum, $25,000 unless changed in Settings (ADR-015), its contractor isn't the owner
(ADR-016), and the contractor's license is in the CSLB snapshot and active (ADR-020). The checks
run cheapest first, so a small permit is excluded at once instead of waiting for a contractor.
"""

from collections import Counter
from collections.abc import Sequence
from datetime import date, datetime, timedelta
from decimal import Decimal

from sqlalchemy.engine import Engine, Row

from sitestart.core import clock, settings_store
from sitestart.core.clock import Week
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.ingestion import repository as ingestion
from sitestart.leads import repository as leads
from sitestart.leads.repository import Evaluation

ALLOWED_STATUSES = frozenset({"issued", "reinstated"})  # ADR-017
OWNER_BUILDER = frozenset({"OWNER", "OWN"})  # ADR-016
WAIT = timedelta(weeks=4)  # ADR-024


class MatchError(RuntimeError):
    """match can't evaluate permits fairly, for example because there is no CSLB snapshot."""


def run(week: Week, *, engine: Engine | None = None, today: date | None = None) -> Outcome:
    today = today or clock.now().date()
    with transaction(engine) as conn:
        if ingestion.contractors_list_date(conn) is None:
            raise MatchError("There is no CSLB snapshot to check licenses against; run collect")
        minimum = Decimal(str(settings_store.get(conn, settings_store.DEFAULT_MINIMUM_VALUE)))

        this_week = ingestion.current_permits_issued(conn, week.start, week.end)
        seen = leads.statuses(conn, [p.permit_number for p in this_week])
        new = [p for p in this_week if p.permit_number not in seen]
        open_numbers = leads.open_permit_numbers(conn)
        reopened = list(ingestion.current_permits(conn, open_numbers).values())
        permits = new + reopened

        contacts = ingestion.current_contractor_contacts(conn, [p.permit_number for p in permits])
        numbers = {
            normalize_license(c.license1) for rows in contacts.values() for c in rows if c.license1
        }
        licenses = ingestion.licenses(conn, sorted(n for n in numbers if n))

        evaluations = [
            evaluate(p, contacts.get(p.permit_number, []), licenses, minimum, week, today)
            for p in permits
        ]
        leads.save_evaluations(conn, evaluations)

    by_status = Counter(e.status for e in evaluations)
    return Outcome(
        counts={
            "new_permits": len(new),
            "rechecked": len(reopened),
            **{status: by_status[status] for status in ("Lead", "Waiting", "Hold", "Excluded")},
        },
        notes=[
            f"Hold: permit {e.permit_number}, license {e.license_number or 'none'} ({e.reason})"
            for e in evaluations
            if e.status == "Hold"
        ],
    )


def evaluate(
    permit: Row,
    contacts: Sequence[Row],
    licenses: dict[str, Row],
    minimum_value: Decimal,
    week: Week,
    today: date,
) -> Evaluation:
    """The status of one permit for the given batch week."""
    value = project_value(permit)

    def verdict(status: str, reason: str | None = None, license_number: str | None = None):
        return Evaluation(permit.permit_number, week.start, status, reason, license_number, value)

    if permit.status not in ALLOWED_STATUSES:
        return verdict("Excluded", f"status {permit.status or 'unknown'}")
    if value is None:
        return verdict("Excluded", "no project value")
    if value < minimum_value:
        return verdict("Excluded", f"value under ${minimum_value:,.0f}")

    out_of_time = _waited_too_long(permit, week)
    contractor = pick_contractor(contacts)
    if contractor is None:
        if out_of_time:
            return verdict("Excluded", "no contractor after 4 weeks")
        return verdict("Waiting", "no contractor yet")

    raw = (contractor.license1 or "").strip()
    if raw.upper() in OWNER_BUILDER:
        return verdict("Excluded", "owner-builder")
    number = normalize_license(raw)
    record = licenses.get(number) if number else None
    if record is None:
        problem = "license not in CSLB" if number else "no license number"
        if out_of_time:
            return verdict("Excluded", f"{problem} after 4 weeks", number or None)
        return verdict("Hold", problem, number or raw or None)
    if record.status != "CLEAR":
        return verdict("Excluded", f"license {record.status}", number)
    if record.expiration_date is not None and record.expiration_date < today:
        return verdict("Excluded", "license expired", number)
    return verdict("Lead", None, number)


def project_value(permit: Row) -> Decimal | None:
    """The revised cost, or the estimated cost if there is no revised one (ADR-015)."""
    return permit.revised_cost if permit.revised_cost is not None else permit.estimated_cost


def pick_contractor(contacts: Sequence[Row]) -> Row | None:
    """The contractor still on the permit (no end date), then the one added most recently."""
    if not contacts:
        return None
    return max(
        contacts,
        key=lambda c: (c.to_date is None, c.from_date or datetime.min, c.data_as_of),
    )


def normalize_license(raw: str | None) -> str:
    """Contacts sometimes pad license numbers with zeros ("000092"); CSLB never does ("92")."""
    text = (raw or "").strip()
    return text.lstrip("0") if text.isdigit() else text


def _waited_too_long(permit: Row, week: Week) -> bool:
    """True once the batch week is 4 or more weeks after the permit's issue week (ADR-024)."""
    if permit.issued_date is None:
        return False
    issue_week = Week.containing(permit.issued_date.date())
    return week.start >= issue_week.start + WAIT
