"""The files a customer receives: an Excel file, the same as CSV, and a table for the email body.

Every column is a government-record field, from city permits or the CSLB list (ADR-010).
"""

import csv
import html
import re
from collections.abc import Sequence
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter
from sqlalchemy.engine import Row

PERMIT_PAGE = "https://dbiweb02.sfgov.org/dbipts/default.aspx?page=Permit&PermitNumber={}"
EMAIL_ROWS = 10

COLUMNS = (
    "Contractor",
    "Phone",
    "License",
    "Contractor type",
    "Permits in the last year",
    "Job address",
    "ZIP code",
    "Neighborhood",
    "Category",
    "Summary",
    "Value",
    "Issued",
    "Permit numbers",
    "Permit page",
)

# Kept in capitals when a contractor's name is tidied.
_SHORT_WORDS = {"OF", "AT", "IN", "ON", "BY", "TO", "CO", "OR", "AN", "MC", "DE", "LA", "EL", "DO"}
_UPPER = {"LLC", "LP", "LLP", "PC", "DBA", "USA", "HVAC", "SF", "CA", "II", "III", "IV", "JV"}


def contractor_name(name: str | None) -> str:
    """CSLB writes names in capitals: 'SKYLINE CONSTRUCTION INC' becomes 'Skyline Construction Inc'.

    Initials ('G B GROUP') and abbreviations such as LLC stay in capitals.
    """
    if not name:
        return ""

    def word(token: str) -> str:
        if "-" in token:
            return "-".join(word(part) for part in token.split("-"))
        bare = token.strip(".,'&").upper()
        if bare in _UPPER or len(bare) <= 1 or any(ch.isdigit() for ch in token):
            return token.upper()
        if len(bare) == 2 and bare not in _SHORT_WORDS:  # usually an acronym: TI, GC, JB
            return token.upper()
        return token[:1].upper() + token[1:].lower()

    return re.sub(r"[A-Za-z0-9'&.-]+", lambda m: word(m.group(0)), name)


def rows(leads: Sequence[Row]) -> list[dict[str, Any]]:
    """One row per lead, in list order, with the columns above."""
    return [
        {
            "Contractor": contractor_name(lead.contractor_name),
            "Phone": lead.contractor_phone or "",
            "License": lead.license_number or "",
            "Contractor type": lead.contractor_type or "",
            "Permits in the last year": lead.activity,
            "Job address": lead.address or "",
            "ZIP code": lead.zipcode or "",
            "Neighborhood": lead.neighborhood or "",
            "Category": lead.category or "",
            "Summary": lead.summary or "",
            "Value": lead.value,
            "Issued": lead.issued_date,
            "Permit numbers": ", ".join([lead.permit_number, *lead.merged_permit_numbers]),
            "Permit page": PERMIT_PAGE.format(lead.permit_number),
        }
        for lead in leads
    ]


def write_files(
    folder: Path, customer_name: str, week_start: date, leads: Sequence[Row]
) -> list[Path]:
    """Writes the Excel file, CSV and email table for one customer's list. Returns their paths."""
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{week_start.isoformat()}-{_slug(customer_name)}"
    table = rows(leads)
    excel, spreadsheet, email = (folder / f"{stem}{ext}" for ext in (".xlsx", ".csv", ".html"))
    write_excel(excel, table, f"Leads for the week of {week_start:%b %-d, %Y}")
    write_csv(spreadsheet, table)
    email.write_text(email_table(customer_name, week_start, table), encoding="utf-8")
    return [excel, spreadsheet, email]


def write_excel(path: Path, table: list[dict[str, Any]], title: str) -> None:
    book = Workbook()
    sheet = book.active
    sheet.title = "Leads"
    sheet.append(list(COLUMNS))
    for cell in sheet[1]:
        cell.font = Font(bold=True)
    for row in table:
        sheet.append([_excel_value(row[column]) for column in COLUMNS])
    value_column = COLUMNS.index("Value") + 1
    issued_column = COLUMNS.index("Issued") + 1
    link_column = COLUMNS.index("Permit page") + 1
    for line in range(2, len(table) + 2):
        sheet.cell(line, value_column).number_format = '"$"#,##0'
        sheet.cell(line, issued_column).number_format = "yyyy-mm-dd"
        link = sheet.cell(line, link_column)
        link.hyperlink, link.value = link.value, "Open"
        link.style = "Hyperlink"
    for index, column in enumerate(COLUMNS, start=1):
        longest = max([len(column), *(len(str(row[column] or "")) for row in table)])
        sheet.column_dimensions[get_column_letter(index)].width = min(max(longest + 2, 10), 60)
    sheet.freeze_panes = "A2"
    book.properties.title = title
    book.save(path)


def write_csv(path: Path, table: list[dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=COLUMNS)
        writer.writeheader()
        for row in table:
            writer.writerow({k: "" if v is None else v for k, v in row.items()})


def email_table(customer_name: str, week_start: date, table: list[dict[str, Any]]) -> str:
    """HTML to paste into the email body: the top leads, with the full list attached."""
    if not table:
        return f"<p>No new leads matched your filters for the week of {week_start:%b %-d}.</p>"
    shown = table[:EMAIL_ROWS]
    columns = ("Contractor", "Phone", "Job address", "Category", "Value", "Summary")
    cell = 'style="border:1px solid #ccc;padding:4px 8px;text-align:left"'
    head = "".join(f"<th {cell}>{c}</th>" for c in columns)
    body = "".join(
        "<tr>" + "".join(f"<td {cell}>{html.escape(_text(row[c]))}</td>" for c in columns) + "</tr>"
        for row in shown
    )
    more = len(table) - len(shown)
    note = f" The other {more} are in the attached file." if more else ""
    return (
        f"<p>{len(table)} new leads for the week of {week_start:%b %-d}.{note}</p>"
        f'<table style="border-collapse:collapse;font-family:sans-serif;font-size:13px">'
        f"<tr>{head}</tr>{body}</table>"
    )


def _excel_value(value: Any) -> Any:
    return float(value) if isinstance(value, Decimal) else value


def _text(value: Any) -> str:
    if isinstance(value, Decimal):
        return f"${value:,.0f}"
    return "" if value is None else str(value)


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "customer"
