# ADR-023: If the CSLB download fails, keep a snapshot up to 14 days old and flag the run

Status: Accepted
Date: 2026-10-01

## Context
`collect` replaces the `contractors` table with each week's CSLB License Master download (ADR-008). The download link is undocumented and CSLB can be down. Failing the whole run when only CSLB fails would mean no lists that week, even though last week's license data is still mostly right.

## Decision
If the CSLB download or the file's format check fails after the client's retries, `collect` looks at the date of the stored snapshot (`list_date`).
- If the snapshot is no more than 14 days older than the run date, `collect` keeps it, finishes the rest of the run, and flags the run with the reason and the snapshot's date.
- If the snapshot is older or missing, the run fails.

A partly loaded download is rolled back, so the stored snapshot is never left half-replaced.

## Consequences
A CSLB outage doesn't stop the week's lists. License statuses can then be up to 14 days old instead of up to 7; the Review tab's license spot-check still catches changes. A flagged run shows amber on the dashboard, and `health` alerts on it in Stage B. Two consecutive weeks of failure stop the pipeline, which forces someone to look.

## Rejected alternatives
- **Fail the run whenever CSLB fails:** no lists that week, though the license data is still mostly right.
- **Keep the previous snapshot however old it is:** license statuses would drift without anyone noticing.
