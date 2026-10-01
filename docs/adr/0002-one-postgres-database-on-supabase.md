# ADR-002: One Postgres database on Supabase

Status: Accepted
Date: 2026-09-30

## Context
Every program and the dashboard share permits, leads, customers and lists.

## Decision
One hosted Postgres database on Supabase: free tier at first, Pro ($25/month, daily backups) once customers pay.

## Consequences
One source of truth that every feature can query. Depends on Supabase's availability.

## Rejected alternatives
- Spreadsheets: no reliable joins or history.
- SQLite on the server: lost when the host restarts.
- A self-managed database: maintenance work.
