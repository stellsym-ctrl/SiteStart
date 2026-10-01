# ADR-008: A weekly CSLB snapshot instead of one-by-one lookups

Status: Accepted
Date: 2026-09-30

## Context
Each lead needs the contractor's license status and phone. The state publishes a free downloadable list with both.

## Decision
`collect` downloads the CSLB list weekly and replaces the `contractors` table; `match` joins on license number.

## Consequences
No scraping and no per-lead requests. Status can be up to a week old, so the Review tab spot-checks licenses with CSLB's instant license check.

## Rejected alternatives
- Automated lookups on the CSLB website: slower, and possibly against its terms.
