"""Checks against the real DataSF, CSLB and Claude services. Run with: RUN_LIVE=1 pytest -m live

These catch changes on the services' side that the saved samples can't. Counts are ranges
because the services keep updating their data.
"""

from datetime import date

import pytest

from sitestart.core.config import get_config
from sitestart.integrations import claude, cslb, datasf

pytestmark = pytest.mark.live

WEEK = (date(2026, 9, 20), date(2026, 9, 26))


def test_datasf_columns_we_use_still_exist():
    assert datasf.missing_columns(datasf.PERMITS) == set()
    assert datasf.missing_columns(datasf.CONTACTS) == set()


def test_datasf_returns_a_normal_week_with_contractor_contacts():
    permits = datasf.fetch_permits_issued(*WEEK)
    numbers = {p.permit_number for p in permits}
    assert 200 < len(numbers) < 500
    assert sum(p.primary_address for p in permits) == len(numbers)

    contacts = datasf.fetch_contractor_contacts(numbers)
    assert {c.role for c in contacts} == {"contractor"}
    assert len({c.permit_number for c in contacts}) > 0.9 * len(numbers)


def test_cslb_download_parses_into_licenses(tmp_path):
    path = cslb.download_license_master(tmp_path / "master.csv")
    licenses = list(cslb.read_licenses(path))
    assert len(licenses) > 200_000
    assert sum(row.status == "CLEAR" for row in licenses) > 0.9 * len(licenses)


def test_claude_labels_a_real_permit_description():
    if not get_config().anthropic_api_key:
        pytest.skip("ANTHROPIC_API_KEY is not set")
    label = claude.label_permit(
        "reroofing: tear off old roof. underlayment; installation of roof material. no hot work.",
        ["Kitchen", "Bathroom", "Roofing", "Tenant improvement"],
    )
    assert label.category == "Roofing"
    assert label.summary
    assert label.input_tokens > 0
