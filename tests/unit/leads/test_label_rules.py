"""The keyword rules, measured against permits labelled by hand."""

import csv
from pathlib import Path

import pytest

from sitestart.core.settings_store import DRAFT_CATEGORIES
from sitestart.leads.label_rules import RULES, rule_category

REFERENCE = Path(__file__).resolve().parents[2] / "fixtures" / "labels" / "reference_set.csv"
REFERENCE_ROWS = list(csv.DictReader(REFERENCE.open()))
CATEGORIES = [*DRAFT_CATEGORIES, "Other"]


def rule_results():
    return [
        (rule_category(row["description"], row["reroof"] == "Y", CATEGORIES), row["category"])
        for row in REFERENCE_ROWS
    ]


def test_the_rules_are_right_at_least_95_percent_of_the_time():
    labelled = [(got, hand) for got, hand in rule_results() if got is not None]
    right = sum(got == hand for got, hand in labelled)
    assert right / len(labelled) >= 0.95, f"{right} of {len(labelled)} right"


def test_the_rules_label_at_least_60_percent_of_leads():
    labelled = sum(1 for got, _ in rule_results() if got is not None)
    assert labelled / len(REFERENCE_ROWS) >= 0.60


def test_the_reference_set_and_rules_use_the_draft_categories():
    assert {row["category"] for row in REFERENCE_ROWS} <= set(CATEGORIES)
    assert {rule.category for rule in RULES} <= set(CATEGORIES)


def test_the_citys_reroof_flag_decides_roofing():
    assert rule_category("tear off existing sbs system", True, CATEGORIES) == "Roofing"


def test_other_is_always_allowed_even_if_the_list_leaves_it_out():
    renewal = "recommencement and completion of work approved under pa#201807305884"
    assert rule_category(renewal, False, DRAFT_CATEGORIES) == "Other"


def test_a_rule_for_a_category_not_on_the_list_is_skipped():
    without_roofing = [c for c in CATEGORIES if c != "Roofing"]
    assert rule_category("re-roofing, no hot works.", True, without_roofing) is None


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        (
            "unit #602: one kitchen, one bathroom. remodel in kind like for like.",
            "Kitchen or bath remodel",
        ),
        # A kitchen job that also adds a bedroom is mixed, so Claude decides.
        ("remodel kitchen. add 1 bedroom and family room at g/f.", None),
        # A late mention isn't the job's subject.
        (
            "interior renovation: kitchen remodel, new lighting at bedroom. add ev charger.",
            None,
        ),
        ("solar permit: installing 12 solar pv modules", "Solar or EV charging"),
        (
            "upgrade existing fire alarm system to comply with sffc section 1103.7.6.1",
            "Fire protection",
        ),
        ("recommencement and completion of work approved under pa#201807305884", "Other"),
        (
            "at&t: modification of an (e) wireless facility. remove and replace 3 antennas",
            "Other",
        ),
        ("3rd fl - tenant improvement construction of new offices", "Tenant improvement"),
        ("", None),
    ],
)
def test_examples(description, expected):
    assert rule_category(description, False, CATEGORIES) == expected
