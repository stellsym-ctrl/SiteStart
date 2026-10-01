# ADR-004: One hourly job that decides what's due, in Pacific time

Status: Accepted
Date: 2026-09-30

## Context
Render schedules jobs in UTC, so fixed schedules shift by an hour with daylight saving. Late approvals on Monday must still send.

## Decision
One cron job, `run_hourly.py`, runs every hour; the code checks Pacific time and the database to decide which programs are due.

## Consequences
One schedule to manage; daylight saving and late approvals handled in code. Each program must be safe to call when it has nothing to do.

## Rejected alternatives
- One cron entry per program: many schedules, daylight saving errors.
- A task queue: unneeded infrastructure.
