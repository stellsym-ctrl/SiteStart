import csv
from dataclasses import fields
from datetime import date
from pathlib import Path

import httpx2
import pytest

from sitestart.core.models import contractors
from sitestart.integrations import cslb

SAMPLE = Path(__file__).resolve().parents[2] / "fixtures" / "cslb" / "MasterLicenseData_sample.csv"


def test_license_row_fields_match_the_contractors_table():
    stored = [c.name for c in contractors.columns if c.name != "list_date"]
    assert [f.name for f in fields(cslb.LicenseRow)] == stored


# --- reading ---------------------------------------------------------------------------------


@pytest.fixture(scope="module")
def licenses():
    return {row.license_number: row for row in cslb.read_licenses(SAMPLE)}


def test_reads_every_license_in_the_sample(licenses):
    assert len(licenses) == 211


def test_the_byte_order_mark_does_not_hide_the_first_column(licenses):
    assert all(number.isdigit() for number in licenses)


def test_license_values_are_parsed(licenses):
    sample = next(iter(csv.DictReader(SAMPLE.open(encoding="utf-8-sig"))))
    row = licenses[sample["LicenseNo"]]
    assert row.business_name == sample["BusinessName"]
    assert row.status == sample["PrimaryStatus"]
    assert row.phone == (sample["BusinessPhone"].strip() or None)
    assert isinstance(row.expiration_date, date)


def test_classifications_are_split_and_normalized(licenses):
    every_code = {code for row in licenses.values() for code in row.classifications}
    assert all("-" not in code and " " not in code and code == code.upper() for code in every_code)
    assert "B" in every_code


def test_the_sample_covers_suspended_licenses(licenses):
    statuses = {row.status for row in licenses.values()}
    assert "CLEAR" in statuses
    assert len(statuses) == 21


@pytest.mark.parametrize(
    ("raw", "normalized"),
    [
        ("C-6", "C6"),
        ("C33", "C33"),
        (" b ", "B"),
        ("B-2", "B2"),
        ("D49", "D49"),
        ("c-61/d-12", "C61/D12"),
    ],
)
def test_normalize_classification(raw, normalized):
    assert cslb.normalize_classification(raw) == normalized


def write_csv(path, header, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(rows)
    return path


def test_a_missing_column_is_reported_by_name(tmp_path):
    header = [c for c in cslb.COLUMNS.values() if c != "PrimaryStatus"]
    path = write_csv(tmp_path / "master.csv", header, [])
    with pytest.raises(cslb.CSLBFormatChanged, match="PrimaryStatus"):
        list(cslb.read_licenses(path))


def test_blank_and_malformed_values(tmp_path):
    header = list(cslb.COLUMNS.values())
    row = {column: "" for column in header}
    row.update(LicenseNo="123456", BusinessName="ACME INC", PrimaryStatus="CLEAR")
    row.update(ExpirationDate="not a date", **{"Classifications(s)": "B| C-10|  "})
    blank_license = {**row, "LicenseNo": "  "}
    path = write_csv(tmp_path / "master.csv", header, [row.values(), blank_license.values()])

    (license_,) = cslb.read_licenses(path)
    assert license_.phone is None
    assert license_.expiration_date is None
    assert license_.classifications == ["B", "C10"]


# --- downloading -----------------------------------------------------------------------------


@pytest.fixture
def no_sleep(monkeypatch):
    delays = []
    monkeypatch.setattr(cslb.time, "sleep", delays.append)
    return delays


@pytest.fixture
def small_minimum(monkeypatch):
    monkeypatch.setattr(cslb, "MIN_DOWNLOAD_BYTES", 1000)


def client_with(*responses):
    queue = list(responses)
    requests = []

    def handler(request):
        requests.append(request)
        response = queue.pop(0)
        if isinstance(response, Exception):
            raise response
        return response

    return httpx2.Client(transport=httpx2.MockTransport(handler)), requests


def csv_response(body: bytes = SAMPLE.read_bytes()):
    return httpx2.Response(200, content=body, headers={"content-type": "text/csv"})


@pytest.mark.usefixtures("small_minimum")
def test_download_saves_the_file(tmp_path):
    http, requests = client_with(csv_response())
    path = cslb.download_license_master(tmp_path / "master.csv", http)
    assert path.read_bytes() == SAMPLE.read_bytes()
    assert str(requests[0].url) == cslb.DOWNLOAD_URL


@pytest.mark.usefixtures("small_minimum")
def test_download_retries_outages(tmp_path, no_sleep):
    http, requests = client_with(httpx2.Response(503), httpx2.ConnectError("down"), csv_response())
    cslb.download_license_master(tmp_path / "master.csv", http)
    assert len(requests) == 3
    assert no_sleep == [10, 60]


def test_download_gives_up_after_the_last_retry(tmp_path, no_sleep):
    http, _ = client_with(*[httpx2.Response(503)] * 3)
    with pytest.raises(cslb.CSLBUnavailable):
        cslb.download_license_master(tmp_path / "master.csv", http)
    assert no_sleep == [10, 60]


def test_an_html_page_instead_of_the_file_is_rejected(tmp_path, no_sleep):
    page = httpx2.Response(
        200, text="<html>Object moved</html>", headers={"content-type": "text/html"}
    )
    http, requests = client_with(page)
    with pytest.raises(cslb.CSLBFormatChanged, match="text/html"):
        cslb.download_license_master(tmp_path / "master.csv", http)
    assert len(requests) == 1  # a changed format is not retried


def test_a_truncated_download_is_retried_then_reported(tmp_path, no_sleep):
    short = b"LicenseNo,BusinessName\n"
    http, requests = client_with(*[csv_response(short)] * 3)
    with pytest.raises(cslb.CSLBUnavailable, match="expected about 78 MB"):
        cslb.download_license_master(tmp_path / "master.csv", http)
    assert len(requests) == 3


def test_an_empty_answer_while_cslb_rebuilds_the_file_is_retried(tmp_path, no_sleep):
    empty = httpx2.Response(200, content=b"")  # what CSLB served on 2026-10-01 around 7 a.m.
    http, requests = client_with(empty, empty, empty)
    with pytest.raises(cslb.CSLBUnavailable, match="empty"):
        cslb.download_license_master(tmp_path / "master.csv", http)
    assert len(requests) == 3
    assert no_sleep == [10, 60]
