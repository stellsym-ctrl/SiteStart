# ADR-011: A weekly batch of issued permits, Sunday to Saturday

Status: Accepted
Date: 2026-09-30

## Context
Customers want one list a week. Issued permits mean fees are paid and work is about to start. The city loads permit data nightly and contacts weekly.

## Decision
The pipeline runs Sunday at 5 a.m. on permits with an `issued_date` in the week just ended, Sunday to Saturday. Permits without a contractor wait up to 4 weeks.

## Consequences
One predictable run, and time for you to review before Monday. A lead can be up to 8 days old when it arrives.

## Rejected alternatives
- Daily runs and alerts: more review work, little extra value for weekly buyers.
- Filed permits instead of issued ones: many never go ahead.
