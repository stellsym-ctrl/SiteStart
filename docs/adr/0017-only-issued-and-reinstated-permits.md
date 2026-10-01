# ADR-017: Only issued and reinstated permits can become leads

Status: Accepted
Date: 2026-09-30

## Context
The design lets a permit become a lead if it is "not cancelled, withdrawn or expired". DataSF uses more than 20 statuses. Blocking only those three lets through revoked, suspend, disapproved and denied permits. It also lets through complete permits, where the work is already finished.

In the week of Sep 20–26, 2026, the permits issued that week had these statuses: issued (314 rows), complete (9), reinstated (3), approved (2) and filed (1).

## Decision
A permit can become a lead only if its current status is `issued` or `reinstated`. Any other status excludes it, with the reason "status" followed by the status, for example "status complete".

## Consequences
A status the city adds later is excluded by default instead of slipping through. Permits whose work finished in the week they were issued are dropped, which was 9 rows that week. Changing the allowed statuses is a code change in `match`.

## Rejected alternatives
- **The design's list of blocked statuses:** it misses statuses that already exist and would let new ones through.
- **Also allowing `complete`:** the work is done, so there is nothing left to sell to.
