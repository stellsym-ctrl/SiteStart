# ADR-027: enrich runs before label

Status: Accepted
Date: 2026-10-02

## Context
The design runs the Sunday programs in step order: `collect`, `match`, `label`, `enrich`, `build_lists`, `check`. `enrich` merges a contractor's leads at the same address into one (ADR-025). Labelling first means paying Claude for leads that are merged away moments later. In the week of Sep 20–26, 2026, that was 9 of 121 leads. `enrich` doesn't use the category or summary, and `label` doesn't use anything `enrich` adds.

## Decision
The Sunday order is `collect`, `match`, `enrich`, `label`, `build_lists`, `check`. The design's step numbers (label 6, enrich 7–8) describe the work, not the run order.

## Consequences
`label` only sees the leads that survive merging, which saves about 7% of Claude calls and avoids labels that are never used. A merged lead is labelled from its own permit's description, the highest-value one.

## Rejected alternatives
- **The design's order:** it pays for labels on leads that are about to be merged away.
