# ADR-025: A contractor's leads at the same street address in the same week become one lead

Status: Accepted
Date: 2026-10-01

## Context
The design has `enrich` merge leads with the same contractor and address in the same week, but doesn't define "same address". One job often produces several permits: one per unit in a building, or separate permits for parts of the same work. In the 12 months to Sep 2026, 672 permits worth $25,000 or more fell into 295 groups sharing a license, a street address and a week, about 6 groups a week.

## Decision
Two Leads are duplicates when all of these match:
- the contractor's license number;
- the street number, street name and street suffix, ignoring the unit and letter case;
- the batch week.

The highest-value permit keeps the lead, and its row lists the other permits' numbers. The others become Excluded, with the reason "merged into" followed by that permit number.

## Consequences
A customer sees one lead per contractor per job site per week, instead of several for the same building. Different contractors at the same address stay separate leads, as do a contractor's permits at the same address in different weeks.

## Rejected alternatives
- **Matching on block and lot (the parcel):** one parcel can hold several buildings with different street addresses.
- **Including the unit:** it splits one building's work into many leads.
