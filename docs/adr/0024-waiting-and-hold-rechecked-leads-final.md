# ADR-024: Waiting and Hold permits are rechecked for 4 weeks; Leads and Excluded are final

Status: Accepted
Date: 2026-10-01

## Context
The design has `match` process each week's permits plus every permit still Waiting. A Waiting permit is rechecked each week and Excluded after 4 weeks. A Hold permit is resolved by hand on the Review tab, and resolved leads join the next week's lists. The design doesn't say:
- whether Hold permits are also rechecked against newer data;
- whether a Hold ever expires;
- whether a Lead or Excluded permit can change when the city's data changes later;
- which week's lists a late lead joins.

`collect` refreshes data for 5 weeks after a permit's issue week (ADR-022), and no longer after that.

## Decision
- Each `match` run evaluates the batch week's permits that haven't been evaluated yet, plus every Waiting or Hold permit.
- Waiting and Hold permits are evaluated again from scratch against the newest data. A Hold permit whose license appears in a newer CSLB snapshot becomes a Lead without anyone acting.
- A permit still Waiting or Hold 4 weeks after its issue week is Excluded, with the reason "no contractor after 4 weeks" or "license not in CSLB after 4 weeks".
- Lead and Excluded are final. Later changes in the city's data don't change them, and the database refuses such an update.
- A permit that becomes a Lead belongs to the lists of the week in which it became one.

## Consequences
Running `match` again for a week changes nothing that was already settled. A lead cancelled by the city after it was found stays a lead; it may already have been sent. Unresolved Hold permits don't pile up, and the 4-week limit matches the period in which `collect` still refreshes their data. Hold permits resolved by hand (Stage B) within the 4 weeks become Leads as the design says.

## Rejected alternatives
- **Evaluating every Lead again each week:** a lead could flip after being sent, and lists would churn.
- **Hold with no time limit:** Hold permits would pile up, judged on data that is no longer refreshed.
