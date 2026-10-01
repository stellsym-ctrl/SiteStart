# ADR-022: Each collect run refreshes the batch week and the 4 weeks before it

Status: Accepted
Date: 2026-10-01

## Context
ADR-011 makes each Sunday's batch the permits issued in the week just ended, and lets permits without a contractor wait up to 4 weeks. A Waiting permit can only become a lead if we see the contractor DataSF adds later, so its contacts must be pulled again. Likewise, a permit cancelled after it was issued only shows as cancelled if its row is pulled again.

`collect` can't ask which permits are Waiting: that status lives in `leads`, which `ingestion` may not import (ADR-012).

## Decision
Each `collect` run pulls the permits issued in the batch week and in the 4 weeks before it, 5 weeks in all, together with the contractor contacts for all of those permits. Row versions already stored are skipped (ADR-018). The batch itself is unchanged: new leads still come only from the week just ended (ADR-011).

## Consequences
A run fetches about 1,600 permits in about 17 requests, which takes seconds. Waiting permits are rechecked against fresh contacts without `collect` knowing which ones are Waiting, and status changes within 5 weeks of issue are seen. Changes after that are not pulled. The database grows only by rows that actually changed.

## Rejected alternatives
- **Only the week just ended:** a Waiting permit would never see a contractor added later.
- **`collect` asks `leads` for Waiting permits:** it breaks the one-way import rules.
- **The scheduler passes the Waiting permits to `collect`:** it ties the scheduler to `match`'s internals for no gain over pulling all 5 weeks.
