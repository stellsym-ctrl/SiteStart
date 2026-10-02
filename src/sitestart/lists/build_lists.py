"""Program: build_lists (step 9).

Makes one Draft list per Trial or Active customer from the week's Leads: the customer's ZIP
codes, categories, minimum value, contractor type and excluded contractors are applied, leads
already sent to them are dropped, and the 25 most valuable are kept. A blank filter means no
filter, and a customer's minimum can only raise the default. A list already reviewed, approved
or sent is left alone. In Stage A it also writes each customer's files to output/<week>/.
"""

from collections.abc import Sequence
from decimal import Decimal
from pathlib import Path

from sqlalchemy.engine import Engine, Row

from sitestart.core import settings_store
from sitestart.core.clock import Week
from sitestart.core.database import transaction
from sitestart.core.outcome import Outcome
from sitestart.customers import repository as customers
from sitestart.leads import repository as leads
from sitestart.leads.match import normalize_license
from sitestart.lists import export
from sitestart.lists import repository as lists

MAX_LEADS = 25
SMALL_LIST = 5
OUTPUT = Path("output")


def run(week: Week, *, engine: Engine | None = None, output: Path = OUTPUT) -> Outcome:
    outcome = Outcome(counts={"customers": 0, "lists": 0, "left_alone": 0, "leads_listed": 0})
    exports: list[tuple[str, list[Row]]] = []
    with transaction(engine) as conn:
        default_minimum = Decimal(
            str(settings_store.get(conn, settings_store.DEFAULT_MINIMUM_VALUE))
        )
        week_leads = leads.week_leads(conn, week.start)
        unlabelled = sum(1 for lead in week_leads if lead.category is None)
        for customer in customers.customers_receiving_lists(conn):
            outcome.counts["customers"] += 1
            chosen = choose(
                week_leads, customer, lists.sent_lead_ids(conn, customer.id), default_minimum
            )
            list_id = lists.save_draft(conn, customer.id, week.start, [lead.id for lead in chosen])
            if list_id is None:
                outcome.counts["left_alone"] += 1
                outcome.notes.append(f"{customer.name}: list already past Draft, left as it is")
                continue
            outcome.counts["lists"] += 1
            outcome.counts["leads_listed"] += len(chosen)
            exports.append((customer.name, chosen))
            if len(chosen) < SMALL_LIST:
                outcome.notes.append(f"{customer.name}: only {len(chosen)} leads this week")
    if unlabelled:
        outcome.notes.append(
            f"{unlabelled} leads have no category yet, so customers who filter by category "
            "don't get them"
        )
    folder = output / week.start.isoformat()
    for name, chosen in exports:
        export.write_files(folder, name, week.start, chosen)
    if exports:
        outcome.notes.append(f"Files written to {folder}/")
    return outcome


def choose(
    week_leads: Sequence[Row], customer: Row, already_sent: set[int], default_minimum: Decimal
) -> list[Row]:
    """The customer's list: matching leads not sent before, most valuable first, at most 25."""
    matching = [
        lead
        for lead in week_leads
        if lead.id not in already_sent and wanted(lead, customer, default_minimum)
    ]
    matching.sort(key=lambda lead: (-(lead.value or 0), -(lead.activity or 0), lead.permit_number))
    return matching[:MAX_LEADS]


def wanted(lead: Row, customer: Row, default_minimum: Decimal) -> bool:
    """Whether a lead passes the customer's filters. A blank filter lets everything through."""
    minimum = max(customer.minimum_value or default_minimum, default_minimum)
    excluded = {normalize_license(number) for number in customer.excluded_licenses}
    return (
        (lead.value or 0) >= minimum
        and (not customer.zip_codes or lead.zipcode in customer.zip_codes)
        and (not customer.categories or lead.category in customer.categories)
        and (not customer.contractor_type or lead.contractor_type == customer.contractor_type)
        and lead.license_number not in excluded
    )
