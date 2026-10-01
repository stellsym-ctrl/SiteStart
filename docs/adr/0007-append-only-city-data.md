# ADR-007: City data is stored append-only

Status: Superseded by ADR-018
Date: 2026-09-30

## Context
Since December 10, 2024, the city's contacts dataset publishes only new and updated rows each week; older rows aren't republished.

## Decision
Permit and contact rows are appended with a pull timestamp and never edited or deleted. The newest row per permit number is the current version.

## Consequences
Full history is kept, and contractor activity counts stay correct. Storage grows slowly, a few hundred megabytes over years.

## Rejected alternatives
- Overwriting with each pull: would lose contacts the city no longer republishes.
