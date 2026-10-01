"""CSLB, California's Contractors State License Board: the License Master file (ADR-008).

The file is a free daily CSV of every renewed or renewable license, about 78 MB and 245,000 rows.
It is downloaded to disk and read one license at a time, so the whole file is never in memory.
Details: docs/data-sources.md.
"""

import csv
import re
import time
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

import httpx2

DOWNLOAD_URL = (
    "https://www.cslb.ca.gov/OnlineServices/DataPortal/DownLoadFile.ashx"
    "?fName=MasterLicenseData&type=C"
)
# The real file is about 78 MB. Anything far smaller is an error page or a truncated download.
MIN_DOWNLOAD_BYTES = 10_000_000
RETRY_DELAYS = (10, 60)  # seconds between download attempts

COLUMNS = {
    "license_number": "LicenseNo",
    "business_name": "BusinessName",
    "phone": "BusinessPhone",
    "address": "MailingAddress",
    "city": "City",
    "state": "State",
    "zipcode": "ZIPCode",
    "business_type": "BusinessType",
    "status": "PrimaryStatus",
    "secondary_status": "SecondaryStatus",
    "expiration_date": "ExpirationDate",
    "classifications": "Classifications(s)",
}


class CSLBError(RuntimeError):
    """The CSLB file could not be downloaded or no longer looks the way we expect."""


class CSLBUnavailable(CSLBError):
    """CSLB could not be reached or kept failing after retries. Worth trying again later."""


class CSLBFormatChanged(CSLBError):
    """The file downloaded but its shape changed: a column we need is gone, or it isn't a CSV."""


@dataclass(frozen=True)
class LicenseRow:
    """One license. Fields match the contractors table, except list_date, which collect sets."""

    license_number: str
    business_name: str
    phone: str | None
    address: str | None
    city: str | None
    state: str | None
    zipcode: str | None
    business_type: str | None
    status: str
    secondary_status: str | None
    expiration_date: date | None
    classifications: list[str]


def download_license_master(dest: Path, client: httpx2.Client | None = None) -> Path:
    """Downloads today's License Master CSV to `dest` and returns it."""
    own_client = client is None
    http = client or httpx2.Client(timeout=httpx2.Timeout(60, read=300), follow_redirects=True)
    try:
        for delay in RETRY_DELAYS:
            try:
                _download(http, dest)
                return dest
            except CSLBUnavailable:
                time.sleep(delay)
        _download(http, dest)  # last attempt: any error now reaches the caller
        return dest
    finally:
        if own_client:
            http.close()


def read_licenses(path: Path) -> Iterator[LicenseRow]:
    """Every license in a downloaded License Master file, one at a time."""
    with path.open(encoding="utf-8-sig", errors="replace", newline="") as file:
        reader = csv.DictReader(file)
        missing = set(COLUMNS.values()) - set(reader.fieldnames or ())
        if missing:
            raise CSLBFormatChanged(f"License Master is missing columns: {sorted(missing)}")
        for row in reader:
            if row["LicenseNo"].strip():
                yield _license(row)


def normalize_classification(code: str) -> str:
    """CSLB writes codes inconsistently ("C-6" next to "C33"); this removes spaces and hyphens."""
    return re.sub(r"[\s-]", "", code).upper()


def _download(http: httpx2.Client, dest: Path) -> None:
    try:
        with http.stream("GET", DOWNLOAD_URL) as response:
            if response.status_code >= 500 or response.status_code == 429:
                raise CSLBUnavailable(f"CSLB answered {response.status_code}")
            if response.status_code >= 400:
                raise CSLBError(f"CSLB rejected the download: {response.status_code}")
            content_type = response.headers.get("content-type", "")
            if content_type and "csv" not in content_type:
                raise CSLBFormatChanged(f"Expected a CSV download, got {content_type!r}")
            size = 0
            with dest.open("wb") as file:
                for chunk in response.iter_bytes(chunk_size=1 << 20):
                    file.write(chunk)
                    size += len(chunk)
    except httpx2.TransportError as error:
        raise CSLBUnavailable(f"Could not download the License Master ({error})") from error
    # While CSLB rebuilds the file it answers 200 with an empty body (seen 2026-10-01 7 a.m.).
    if size == 0:
        raise CSLBUnavailable("CSLB served an empty License Master; it may be rebuilding it")
    if size < MIN_DOWNLOAD_BYTES:
        raise CSLBUnavailable(f"Download stopped at {size:,} bytes; expected about 78 MB")


def _license(row: dict[str, Any]) -> LicenseRow:
    value = {field: _text(row.get(column)) for field, column in COLUMNS.items()}
    return LicenseRow(
        license_number=value["license_number"],
        business_name=value["business_name"] or "",
        phone=value["phone"],
        address=value["address"],
        city=value["city"],
        state=value["state"],
        zipcode=value["zipcode"],
        business_type=value["business_type"],
        status=value["status"] or "",
        secondary_status=value["secondary_status"],
        expiration_date=_date(value["expiration_date"]),
        classifications=[
            normalize_classification(code)
            for code in (value["classifications"] or "").split("|")
            if code.strip()
        ],
    )


def _text(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _date(value: str | None) -> date | None:
    """CSLB dates are MM/DD/YYYY."""
    if value is None:
        return None
    try:
        return datetime.strptime(value, "%m/%d/%Y").date()
    except ValueError:
        return None
