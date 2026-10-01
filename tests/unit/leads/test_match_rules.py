"""match's rules, one permit at a time, without a database."""

from dataclasses import replace
from datetime import date, datetime
from decimal import Decimal

import pytest

from sitestart.core.clock import Week
from sitestart.integrations.cslb import LicenseRow
from sitestart.integrations.datasf import ContactRow, PermitRow
from sitestart.leads.match import evaluate, normalize_license, pick_contractor

WEEK = Week(date(2026, 9, 20))
TODAY = date(2026, 9, 27)
MINIMUM = Decimal("25000")

PERMIT = PermitRow(
    permit_number="202609210001",
    record_id="1",
    primary_address=True,
    permit_type_definition="otc alterations permit",
    status="issued",
    status_date=None,
    filed_date=None,
    issued_date=datetime(2026, 9, 22, 10, 0),
    completed_date=None,
    description="kitchen remodel",
    estimated_cost=Decimal("80000"),
    revised_cost=Decimal("100000"),
    street_number="100",
    street_number_suffix=None,
    street_name="Main",
    street_suffix="St",
    unit=None,
    unit_suffix=None,
    block=None,
    lot=None,
    zipcode="94110",
    neighborhood="Mission",
    latitude=None,
    longitude=None,
    reroof=False,
    data_as_of=datetime(2026, 9, 23),
)
CONTRACTOR = ContactRow(
    contact_id=1,
    pts_agent_id=1,
    permit_number=PERMIT.permit_number,
    role="contractor",
    firm_name="Acme Builders",
    firm_address=None,
    firm_city=None,
    firm_state=None,
    firm_zipcode=None,
    license1="123456",
    license2=None,
    from_date=datetime(2026, 9, 1),
    to_date=None,
    data_as_of=datetime(2026, 9, 23),
)
LICENSE = LicenseRow(
    license_number="123456",
    business_name="ACME BUILDERS INC",
    phone="(415) 555 0100",
    address=None,
    city=None,
    state="CA",
    zipcode=None,
    business_type="Corporation",
    status="CLEAR",
    secondary_status=None,
    expiration_date=date(2027, 6, 30),
    classifications=["B"],
)


def judge(permit=PERMIT, contacts=(CONTRACTOR,), licenses=None, week=WEEK, today=TODAY):
    licenses = {LICENSE.license_number: LICENSE} if licenses is None else licenses
    result = evaluate(permit, list(contacts), licenses, MINIMUM, week, today)
    return result.status, result.reason


def test_a_permit_that_passes_every_check_is_a_lead():
    result = evaluate(PERMIT, [CONTRACTOR], {"123456": LICENSE}, MINIMUM, WEEK, TODAY)
    assert (result.status, result.reason) == ("Lead", None)
    assert (result.license_number, result.value, result.week) == ("123456", 100000, WEEK.start)


# --- permit status (ADR-017) -----------------------------------------------------------------


@pytest.mark.parametrize("status", ["complete", "cancelled", "expired", "revoked", "filed"])
def test_only_issued_and_reinstated_permits_can_be_leads(status):
    assert judge(replace(PERMIT, status=status)) == ("Excluded", f"status {status}")


def test_a_reinstated_permit_can_be_a_lead():
    assert judge(replace(PERMIT, status="reinstated"))[0] == "Lead"


def test_a_permit_with_no_status_is_excluded():
    assert judge(replace(PERMIT, status=None)) == ("Excluded", "status unknown")


# --- value (ADR-015) -------------------------------------------------------------------------


def test_value_is_the_revised_cost():
    revised_lower = replace(PERMIT, revised_cost=Decimal("24999"), estimated_cost=Decimal("90000"))
    assert judge(revised_lower) == ("Excluded", "value under $25,000")


def test_value_falls_back_to_the_estimated_cost():
    assert judge(replace(PERMIT, revised_cost=None, estimated_cost=Decimal("25000")))[0] == "Lead"


def test_a_permit_with_no_value_is_excluded():
    no_value = replace(PERMIT, revised_cost=None, estimated_cost=None)
    assert judge(no_value) == ("Excluded", "no project value")


def test_a_small_permit_is_excluded_at_once_rather_than_waiting():
    small = replace(PERMIT, revised_cost=Decimal("5000"))
    assert judge(small, contacts=[]) == ("Excluded", "value under $25,000")


# --- contractor (ADR-016, ADR-024) -----------------------------------------------------------


def test_no_contractor_yet_means_waiting():
    assert judge(contacts=[]) == ("Waiting", "no contractor yet")


@pytest.mark.parametrize(("weeks_later", "status"), [(3, "Waiting"), (4, "Excluded")])
def test_waiting_ends_4_weeks_after_the_issue_week(weeks_later, status):
    later = Week(date.fromordinal(WEEK.start.toordinal() + 7 * weeks_later))
    assert judge(contacts=[], week=later)[0] == status


def test_a_contractor_found_in_the_last_week_still_makes_a_lead():
    later = Week(date(2026, 10, 18))  # 4 weeks after the issue week
    assert judge(week=later)[0] == "Lead"


@pytest.mark.parametrize("license1", ["OWNER", "OWN", " own "])
def test_owner_builders_are_excluded(license1):
    assert judge(contacts=[replace(CONTRACTOR, license1=license1)]) == ("Excluded", "owner-builder")


# --- license (ADR-020) -----------------------------------------------------------------------


def test_a_license_not_in_cslb_goes_on_hold():
    assert judge(licenses={}) == ("Hold", "license not in CSLB")


def test_hold_ends_4_weeks_after_the_issue_week():
    later = Week(date(2026, 10, 18))
    assert judge(licenses={}, week=later) == ("Excluded", "license not in CSLB after 4 weeks")


def test_a_contractor_without_a_license_number_goes_on_hold():
    assert judge(contacts=[replace(CONTRACTOR, license1=None)]) == ("Hold", "no license number")


def test_a_zero_padded_license_number_matches_cslb():
    swinerton = replace(LICENSE, license_number="92")
    contacts = [replace(CONTRACTOR, license1="000092")]
    result = evaluate(PERMIT, contacts, {"92": swinerton}, MINIMUM, WEEK, TODAY)
    assert (result.status, result.license_number) == ("Lead", "92")


def test_a_suspended_license_is_excluded():
    suspended = replace(LICENSE, status="Work Comp Susp")
    assert judge(licenses={"123456": suspended}) == ("Excluded", "license Work Comp Susp")


def test_an_expired_license_is_excluded():
    expired = replace(LICENSE, expiration_date=date(2026, 9, 26))
    assert judge(licenses={"123456": expired}) == ("Excluded", "license expired")


def test_a_license_expiring_today_is_still_active():
    assert judge(licenses={"123456": replace(LICENSE, expiration_date=TODAY)})[0] == "Lead"


# --- helpers ---------------------------------------------------------------------------------


def test_the_contractor_still_on_the_permit_wins_over_a_replaced_one():
    replaced = replace(CONTRACTOR, license1="111111", to_date=datetime(2026, 9, 10))
    current = replace(CONTRACTOR, license1="222222", from_date=datetime(2026, 8, 1))
    assert pick_contractor([replaced, current]).license1 == "222222"


def test_among_current_contractors_the_newest_wins():
    older = replace(CONTRACTOR, license1="111111", from_date=datetime(2026, 8, 1))
    newer = replace(CONTRACTOR, license1="222222", from_date=datetime(2026, 9, 15))
    assert pick_contractor([newer, older]).license1 == "222222"


def test_no_contacts_means_no_contractor():
    assert pick_contractor([]) is None


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [("000092", "92"), (" 123456 ", "123456"), ("1159520", "1159520"), ("A12", "A12"), ("", "")],
)
def test_normalize_license(raw, normalized):
    assert normalize_license(raw) == normalized
