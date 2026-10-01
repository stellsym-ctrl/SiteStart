# ADR-026: A merged lead's value is the sum of its permits' values

Status: Accepted
Date: 2026-10-01

## Context
When permits merge into one lead (ADR-025), the lead needs one value. Value drives the sort order of each list and each customer's minimum-value filter. Merged permits usually split one job, such as several units in one building.

## Decision
A merged lead's value is the sum of the values of the Leads merged into it, each value taken as ADR-015 defines. Merging happens in `enrich`, after `match` has applied the $25,000 threshold to each permit separately. So a permit under $25,000 is never merged in, even at the same address.

## Consequences
A multi-permit job ranks by its full size, and a customer's minimum value is compared with the whole job. Two permits that are each under $25,000 still don't make a lead, even if together they would; the threshold stays a per-permit rule, as the design states it.

## Rejected alternatives
- **The largest permit's value:** it understates jobs split across several permits.
- **Merging before the $25,000 threshold:** it would move part of `enrich` ahead of `match` and change the order of the programs.
