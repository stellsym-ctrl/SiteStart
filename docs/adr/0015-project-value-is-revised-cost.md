# ADR-015: A permit's project value is its revised cost

Status: Accepted
Date: 2026-09-30

## Context
A permit becomes a lead only if its project value is $25,000 or more, and lists are sorted by value. DataSF gives two figures: `estimated_cost`, the applicant's figure at filing, and `revised_cost`, the figure after the city's plan review. Both arrive as text.

In the week of Sep 20–26, 2026, `revised_cost` was present on every permit row. Of the 328 rows with both figures, the revised cost equalled the estimate on 251, was higher on 73 and was lower on 4.

## Decision
A permit's value is its `revised_cost`. If that is missing or not a number, it is the `estimated_cost`. If neither is usable, `match` excludes the permit with the reason "no project value".

## Consequences
The $25,000 threshold and the sort order use the figure the city settled on after review, which is usually the same as the estimate or higher. Customers see the same value the city's records show.

## Rejected alternatives
- **`estimated_cost`:** it's the applicant's first figure, and the city raises it on about a fifth of permits.
- **The larger of the two:** there's no reason to prefer whichever figure is higher, and it would mix the two sources from one permit to the next.
