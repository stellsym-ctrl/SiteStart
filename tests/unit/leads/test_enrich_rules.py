"""enrich's rules, without a database."""

from decimal import Decimal
from types import SimpleNamespace

import pytest

from sitestart.leads.enrich import (
    Candidate,
    Merge,
    contractor_type,
    format_address,
    plan_merges,
    street_key,
)


def permit(number="1200", name="California", suffix="St", unit=None, unit_suffix=None, nsuf=None):
    return SimpleNamespace(
        street_number=number,
        street_number_suffix=nsuf,
        street_name=name,
        street_suffix=suffix,
        unit=unit,
        unit_suffix=unit_suffix,
    )


# --- addresses -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("fields", "address"),
    [
        ({}, "1200 California St"),
        ({"unit": "24", "unit_suffix": "C"}, "1200 California St, Unit 24C"),
        ({"unit": "0"}, "1200 California St"),  # DataSF's way of saying no unit
        ({"number": "1360", "name": "09th", "suffix": "Av", "unit": "7"}, "1360 9th Av, Unit 7"),
        ({"number": "151", "nsuf": "A", "name": "Ralston"}, "151A Ralston St"),
        ({"suffix": None}, "1200 California"),
        ({"number": None}, "California St"),
        ({"name": None, "suffix": None}, None),
    ],
)
def test_format_address(fields, address):
    assert format_address(permit(**fields)) == address


def test_the_street_key_ignores_the_unit_and_letter_case():
    assert street_key(permit(unit="5")) == street_key(permit(name="CALIFORNIA", suffix="st"))
    assert street_key(permit(name="09th", suffix="Av")) == street_key(
        permit(name="9th", suffix="Av")
    )


def test_a_letter_after_the_street_number_is_a_different_building():
    assert street_key(permit(nsuf="A")) != street_key(permit())


def test_no_street_key_without_a_number_or_name():
    assert street_key(permit(number=None)) is None
    assert street_key(None) is None


# --- contractor type (ADR-021) ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("classes", "kind"),
    [
        (["B"], "General"),
        (["A", "C10"], "General"),
        (["B2"], "General"),
        (["C10", "C36"], "Specialty"),
        (["C61/D12"], "Specialty"),
        ([], "Specialty"),
    ],
)
def test_contractor_type(classes, kind):
    assert contractor_type(classes) == kind


# --- merging (ADR-025, ADR-026) --------------------------------------------------------------

STREET = ("201", "post", "st")


def candidate(number, value, license_number="295897", street=STREET, merged=()):
    value = None if value is None else Decimal(value)
    return Candidate(number, license_number, value, tuple(merged), street)


def test_the_highest_value_keeps_the_lead_and_the_values_add_up():
    merges = plan_merges(
        [candidate("A", "300000"), candidate("B", "500000"), candidate("C", "100000")]
    )
    assert merges == [Merge("B", ("A", "C"), Decimal("900000"), ("A", "C"))]


def test_a_tie_goes_to_the_lowest_permit_number():
    (merge,) = plan_merges([candidate("B", "100000"), candidate("A", "100000")])
    assert merge.keeper == "A"


def test_different_contractors_or_addresses_stay_apart():
    merges = plan_merges(
        [
            candidate("A", "100000"),
            candidate("B", "100000", license_number="999999"),
            candidate("C", "100000", street=("50", "california", "st")),
        ]
    )
    assert merges == []


def test_leads_without_an_address_or_license_never_merge():
    merges = plan_merges(
        [candidate("A", "1", street=None), candidate("B", "1", street=None)]
        + [candidate("C", "1", license_number=None), candidate("D", "1", license_number=None)]
    )
    assert merges == []


def test_a_later_lead_folds_into_an_earlier_merge():
    earlier_keeper = candidate("B", "900000", merged=("A", "C"))
    merges = plan_merges([earlier_keeper, candidate("D", "50000")])
    assert merges == [Merge("B", ("D",), Decimal("950000"), ("A", "C", "D"))]


def test_a_bigger_newcomer_takes_over_and_inherits_the_merged_permits():
    earlier_keeper = candidate("B", "300000", merged=("A",))
    merges = plan_merges([earlier_keeper, candidate("E", "400000")])
    assert merges == [Merge("E", ("B",), Decimal("700000"), ("A", "B"))]
