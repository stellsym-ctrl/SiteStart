# Data sources

What the pipeline pulls, from where, and what the data actually looks like. Checked against live
data on 2026-09-30, using permits issued Sun Sep 20 – Sat Sep 26, 2026. Samples from that check
are in `tests/fixtures/`.

## DataSF: Building Permits

- **Dataset:** `i98e-djp9`, 1.3M rows, loaded nightly.
- **Host:** `https://data.sf.gov/resource/i98e-djp9.json`. The old host `data.sfgov.org` now
  answers with a 301 redirect, so use the new host.
- **Weekly query:** `$where=issued_date between '<Sun>T00:00:00' and '<Sat>T23:59:59'`, with `$limit`
  set high. `issued_date` is a local San Francisco timestamp with no time zone, so the week window
  is written in Pacific dates and needs no conversion.
- **Several rows per permit:** a permit has one row per address. Last week there were 329 rows for
  298 permits. `primary_address_flag = 'Y'` marks exactly one row per permit, and `record_id`
  identifies the row.
- **Incremental since 12/10/2024:** new and changed rows are published, and changed rows are
  updated in place (`data_as_of`, `data_loaded_at`). Old rows stay queryable, so the full
  history can be backfilled through the API: about 72,000 issued-permit rows in 3 years.
- **Costs are text:** `estimated_cost` and `revised_cost` come as strings such as `"202000.0"`.
  `revised_cost` was present on every row, and it was equal to or higher than `estimated_cost` on 98% of rows.
- **Status values** (all time, lowercase): complete, issued, expired, cancelled, filed, withdrawn,
  reinstated, approved, filing, suspend, disapproved, triage, revoked, plancheck, appeal, issuing,
  denied, inspection, incomplete, unknown, upheld, granted, overruled, and a few blanks. Rows
  issued last week had status issued (314), complete (9), reinstated (3), approved (2) or filed (1).
- **Other useful columns:** `zipcode` and `neighborhoods_analysis_boundaries` were filled on every
  row. `reroof = 'Y'` marks re-roofing. `permit_type_definition` is "otc alterations permit" for
  92% of rows, so `description` is the only real signal for categories.
- **Volume:** 238–333 permits issued per week over the last 8 weeks. The low week was Labor Day.
  Monthly volume fell from about 2,000 in 2025 to 1,363 in August 2026, mostly because permit
  types are moving to PermitSF (see below).
- **Timing:** permits are issued Monday to Friday only (2 of about 3,900 in 12 weeks were on a
  weekend). DataSF loads each night around 10:30 p.m. Pacific, so the Sunday 5 a.m. run sees the
  whole week.

## DataSF: Building Permits Contacts

- **Dataset:** `3pee-9qhc`, 1.0M rows. The description says it loads weekly, but `data_loaded_at`
  shows daily loads. It is incremental since 12/10/2024, like the permits dataset.
- **Query:** `$where=permit_number in (...)`, in chunks of 100 permit numbers.
- **Coverage:** by Wednesday, 296 of last week's 298 permits had contacts, and 287 had a
  `role = 'contractor'` row.
- **Roles:** contractor, authorized agent-others, architect, engineer, project contact, payor,
  designer, pmt consultant/expediter, lessee.
- **Licenses:** the contractor license is in `license1`. `license2` was empty on every contractor
  row. Values are 6–7 digit numbers, or `OWNER`/`OWN` for owner-builders (54 of 289 contractor rows).
- **Replaced contractors:** a set `to_date` means the contractor was replaced. This was rare: 1 row,
  and 2 permits had more than one contractor row.
- **Personal data:** `first_name`, `last_name` and `agent_*` hold individuals' names and addresses.
  On payor and project contact rows, `firm_name` is often a homeowner or family trust, for example
  "… Family Lvg Tr". The fixture keeps only contractor firm fields.

## CSLB: License Master

- **Download:** `GET https://www.cslb.ca.gov/OnlineServices/DataPortal/DownLoadFile.ashx?fName=MasterLicenseData&type=C`.
  This is a plain GET with no session or form steps. It returns a 78 MB CSV (UTF-8 with BOM, about
  245,000 rows). `type=C` is CSV; the portal also offers Excel. The page at
  `/onlineservices/dataportal/ContractorList` says the file is updated daily.
- **What it covers:** renewed licenses and expired-but-renewable ones. Cancelled, revoked and
  non-renewable licenses are not in the file at all, so a missing license may be dead rather than
  unknown.
- **Columns used:** `LicenseNo` (numeric text, unique), `BusinessName`, `BusinessPhone` (formatted
  `(415) 377 5979`, empty on 246 rows), `MailingAddress`, `City`, `State`, `ZIPCode`,
  `BusinessType`, `PrimaryStatus`, `ExpirationDate` (`MM/DD/YYYY`), `Classifications(s)` (the
  column name includes `(s)`), `LastUpdate`.
- **Status:** `PrimaryStatus` is `CLEAR` (94%) or one of 20 kinds of suspension, such as
  `Contr Bond Susp` or `Work Comp Susp`.
- **Classifications:** separated by `"| "`, for example `A| B| C10| C36`. Codes are written
  inconsistently (`C-6` and `C33` both appear), so they need normalizing before comparison.
- **Join:** 171 of the 172 numeric licenses from last week were in the file, all with a phone.
  The one miss, `000092`, is Swinerton Builders' real license 92 padded with zeros: contacts
  sometimes pad license numbers, and CSLB never does, so `match` strips leading zeros first.
  Over 3 years, 11 license numbers only match this way.

## PermitSF: permit types moving out of our source

San Francisco is moving permit types from DBI's system, which feeds the Building Permits
dataset above, to a new OpenGov system called PermitSF. PermitSF has its own dataset,
`tyz3-vt28` (created February 2026), which has **no contractor, license, description or
project-value fields**, only the record type, dates, address and a link to the record's page.
No PermitSF contacts dataset exists as of 2026-10-01.

| Type in PermitSF | Since | Per month | Effect on the Building Permits dataset |
| --- | --- | --- | --- |
| Doors, siding, windows | Mar 2026 | about 200 | Window and siding permits halved, from about 330 to 150 a month |
| Reroofing | Jul 2026 | about 360 | Reroof permits fell from about 300 to 4 a month |
| Kitchen or bath remodeling | Sep 2026 | 88 in its first month | Kitchen and bath permits began to fall in September |
| Electrical, plumbing and mechanical | Sep 2026 | about 630 each | Not in Building Permits anyway |
| Fire alarm, fire sprinkler, signs | Feb–Jul 2026 | 20–160 | Small |

Of the 4,833 permits worth $25,000 or more issued July–December 2025, 8% were reroofs, which are
now effectively gone from our source, and 38% mention a kitchen or bath. Only standalone kitchen
and bath remodels appear to be moving, so the true share at risk is lower but likely large. If
more types move, lead supply shrinks, and those permits can't be matched to contractors from
the published data. This is a product risk for the founder; see the handoff doc's Open items.

## CSLB: when the file is unavailable

On 2026-10-01 the download answered `200 OK` with an empty body, and the portal showed "Updated
as of" with no date, from at least 6:54 a.m. until between 6:59 and 7:04 a.m. Pacific. CSLB was
apparently rebuilding the file. It downloaded normally the evening before and again from 7:04
a.m., when it held 245,529 licenses. When the gap starts is unknown. The client treats an empty or short download as
temporary (`CSLBUnavailable`) and retries; `collect` then keeps a snapshot up to 14 days old
(ADR-023). If the gap regularly covers Sunday 5 a.m., the CSLB download should move to a
different hour in Stage B.

## Last week through the `match` rules

These counts apply the rules decided in ADR-015 to ADR-017 and ADR-020.

| Result | Permits | Detail |
| --- | --- | --- |
| Lead | 118 | 88 contractors, 23 ZIP codes, median value $139k; 115 General, 3 Specialty (ADR-021) |
| Waiting | 10 | No contractor row yet |
| Hold | 2 | License not in CSLB |
| Excluded | 168 | 105 under $25k, 50 owner-builder, 12 by status (9 complete, 2 approved, 1 filed), 1 suspended license |

The `match` program itself, run on 2026-10-01 with that day's data, gave **121 Lead, 4 Waiting,
0 Hold and 172 Excluded**. The differences from the dry run above are expected:
- The data is a day fresher, so 6 Waiting permits have contractors now.
- Swinerton's zero-padded license `000092` now matches CSLB license 92.
- `match` checks value before the contractor, so small owner-builder permits are excluded as
  "value under $25,000".

Leads cluster downtown: 94111 had 17 and 94105 had 12. Most residential ZIP codes had 2–8 each, so
customers with narrow ZIP filters will often get lists of fewer than 5 leads.

## Decisions taken from this check

| Question | Decision |
| --- | --- |
| Which cost is the project value? | `revised_cost`, falling back to `estimated_cost` ([ADR-015](adr/0015-project-value-is-revised-cost.md)) |
| What happens to owner-builder permits? | Excluded, reason "owner-builder" ([ADR-016](adr/0016-owner-builder-permits-excluded.md)) |
| Which statuses can become leads? | Only `issued` and `reinstated` ([ADR-017](adr/0017-only-issued-and-reinstated-permits.md)) |
| Which row is a permit's current version? | Its newest row with `primary_address_flag = 'Y'`; replaces ADR-007 ([ADR-018](adr/0018-append-only-with-primary-address-version.md)) |
| Which contacts are stored? | Contractor rows only, with no personal names ([ADR-019](adr/0019-store-only-contractor-contacts.md)) |
| When is a license active? | `PrimaryStatus = 'CLEAR'` and not expired ([ADR-020](adr/0020-active-license-is-clear-and-unexpired.md)) |
| What is a lead's contractor type? | General if the license holds A, B or B2; otherwise Specialty ([ADR-021](adr/0021-contractor-type-general-or-specialty.md)) |
