# ADR-021: Contractor type is General or Specialty, from CSLB classifications

Status: Accepted
Date: 2026-09-30

## Context
Customers can filter leads by contractor type, but the design doesn't define the types. Each CSLB license lists its classifications in one field, separated by `| ` (for example `A| B| C10| C36`), and the codes are written inconsistently (`C-6` next to `C33`).

CSLB groups its classifications into general engineering (A), general building (B), residential remodeling (B-2) and specialty (C, with limited specialties written as D codes). `ASB` and `HAZ` are certifications, not classifications. In the week of Sep 20–26, 2026, 161 of 171 contractors held a B, and 115 of 118 leads went to a contractor holding A, B or B-2.

## Decision
`collect` normalizes classification codes by removing spaces and hyphens and using upper case, so `C-6` becomes `C6`. It stores them on each license in `contractors`. `enrich` sets a lead's contractor type to:
- **General** if the license holds A, B or B2;
- **Specialty** otherwise.

## Consequences
The filter lets a customer target or avoid specialty contractors. Almost every lead is General, so for most customers the filter changes little. Because the full classification list stays in `contractors`, a filter by trade, such as electrical or plumbing, can be added later without a new download.

## Rejected alternatives
- **Filter by individual trade codes now:** no customer has asked for it, and it needs a more complex filter on the dashboard.
- **B alone as General:** it would call general engineering and residential remodeling contractors Specialty, against CSLB's own grouping.
- **`BusinessType` (sole owner, corporation and so on):** it describes the business's legal form, not the work it does.
