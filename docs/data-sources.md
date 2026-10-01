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
  The one miss was `000092`, which looks like a placeholder.

## Last week through the `match` rules

These counts treat owner-builders as Excluded and use `revised_cost` as the value. Both are still
open questions (see below).

| Result | Permits | Detail |
| --- | --- | --- |
| Lead | 118 | 88 contractors, 23 ZIP codes, median value $139k |
| Waiting | 11 | No contractor row yet |
| Hold | 2 | License not in CSLB |
| Excluded | 167 | 113 under $25k, 53 owner-builder, 1 suspended license |

Leads cluster downtown: 94111 had 17 and 94105 had 12. Most residential ZIP codes had 2–8 each, so
customers with narrow ZIP filters will often get lists of fewer than 5 leads.

## Open questions for the design

Each one has a recommendation. Answering a question that changes an accepted ADR, as 4 and 5 would,
means writing a new ADR.

1. **Project value:** use `revised_cost`. It is always present and is the figure after review.
2. **Owner-builders** (`OWNER`/`OWN`, about 18% of permits): exclude them with the reason
   "owner-builder". The design only defines Waiting as "no contractor yet", which doesn't fit.
3. **Which statuses can be leads:** allow only `issued` and `reinstated`. Blocking statuses misses
   revoked, suspend, disapproved and denied, and `complete` means the work is already done.
4. **Current version of a permit:** take the newest row among rows with `primary_address_flag = 'Y'`,
   not simply the newest row per permit number as ADR-007 says.
5. **Which contacts to store:** keep only `role = 'contractor'` rows, without `first_name` and
   `last_name`. Other roles hold homeowner names that the product never uses (ADR-010).
6. **Active license:** `PrimaryStatus = 'CLEAR'` and `ExpirationDate` today or later.
7. **`contractor_type`:** work it out from the normalized classifications: `B` means general
   building, otherwise specialty. 161 of last week's 171 contractors held a `B`.
