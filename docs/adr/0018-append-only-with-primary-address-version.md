# ADR-018: City data is stored append-only; a permit's current version is its newest primary-address row

Status: Accepted
Date: 2026-09-30
Supersedes: ADR-007

## Context
ADR-007 stores permit and contact rows append-only and treats the newest row per permit number as the current version. A check of live data showed three things it didn't account for:

- DataSF publishes one permit row per address on the permit. In the week of Sep 20–26, 2026 there were 329 rows for 298 permits. `primary_address_flag = 'Y'` marks exactly one row per permit, so "the newest row per permit number" could pick a secondary address.
- Since 12/10/2024, both the permits and the contacts datasets publish only new and changed rows, not only contacts as ADR-007 says. Changed rows are updated in place, so earlier versions survive only if we keep them.
- Each version of a row can be identified by `(record_id, data_as_of)` for permits and `(id, pts_agent_id, role, data_as_of)` for contacts. Across all 1.3M permit rows and 1.0M contact rows, these combinations are never missing and never repeated.

## Decision
- Permit and contact rows are appended with a pull timestamp and never edited or deleted.
- A row version that is already stored is not stored again, so pulling the same data twice adds nothing.
- A permit's current version is its newest row, by `data_as_of`, among the rows with `primary_address_flag = 'Y'`. Its other rows are kept for history but not used for leads.
- A contact's current version is the newest row, by `data_as_of`, for its `(id, pts_agent_id, role)`.

## Consequences
Each lead has exactly one address, the one the city treats as primary. Full history is kept, and contractor activity counts stay correct. Pulls can be repeated safely, which the hourly retries need (ADR-004). Storage still grows slowly, a few hundred megabytes over years.

## Rejected alternatives
- **The newest row per permit number (ADR-007 as written):** it picks an arbitrary address on multi-address permits.
- **DataSF's separate deduplicated-permits dataset:** it adds a second dataset to depend on, for something one column of the main dataset already gives us.
- **Overwriting rows on each pull:** it loses earlier versions, which DataSF itself no longer keeps.
