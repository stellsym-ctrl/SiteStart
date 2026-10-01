# ADR-001: One Python app, not separate services

Status: Accepted
Date: 2026-09-30

## Context
One part-time founder builds and runs the product. The load is a few hundred permits and under 100 customers a week.

## Decision
A single Python application organized in feature folders.

## Consequences
One codebase, one deploy, simple debugging. A feature can be split out later if it ever needs to scale on its own.

## Rejected alternatives
- Separate services or serverless functions per program: more moving parts and no benefit at this size.
