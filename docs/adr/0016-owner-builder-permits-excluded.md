# ADR-016: Owner-builder permits are excluded

Status: Accepted
Date: 2026-09-30

## Context
When a property owner does the work themselves, the permit's contractor contact has `OWNER` or `OWN` as its license number. In the week of Sep 20–26, 2026, this was true of 54 of 289 contractor contact rows, about 18% of permits.

The design defines two holding statuses. Waiting means no contractor yet, re-checked for 4 weeks. Hold means the license number is not in the CSLB list and you resolve it by hand. An owner-builder permit fits neither: there is no contractor to sell, and waiting won't produce one. Selling it would also mean selling a homeowner's project, which ADR-010 rules out.

## Decision
`match` gives a permit status Excluded, with the reason "owner-builder", when its current contractor's license is `OWNER` or `OWN`. Spaces and letter case are ignored.

## Consequences
Owner-builder permits never reach Waiting or Hold, so they don't count against the Waiting total or appear on the Review tab. If an owner later hires a contractor, the permit stays excluded. That case is rare, and we accept losing it.

## Rejected alternatives
- **Waiting:** the permit would sit for 4 weeks and then be excluded anyway, while inflating the Waiting count.
- **Hold:** it would ask for a manual decision that always ends the same way.
