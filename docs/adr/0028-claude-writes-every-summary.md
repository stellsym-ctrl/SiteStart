# ADR-028: Claude writes every lead's summary; rules decide the category where they match

Status: Accepted
Date: 2026-10-02

## Context
ADR-009 labels leads with simple rules first and Claude for the rest, from a fixed category list. The design has `label` add a category and a summary to each lead. Rules can choose a category but can't write a summary. City permit descriptions are lower-case and abbreviated ("(e)", "(n)", "pa#"), and the summary is what customers read. Claude Haiku 4.5 costs about $0.001 per lead.

## Decision
Every lead gets one Claude request that returns a category and a summary.
- If a rule matched, the rule's category is kept and Claude's is ignored (label source "rules").
- Otherwise Claude's category is used (label source "claude").

If Claude is unavailable, leads keep any rule category, have no summary yet, and the run is flagged; the next run fills them in.

## Consequences
Every customer sees summaries written the same way. Categories stay predictable wherever a rule applies, which is the point of ADR-009. Labelling costs about $0.50 a month at about 110 leads a week, well inside the $10–40 budget. Without an API key, leads have categories from rules but no summaries.

## Rejected alternatives
- **A tidied permit description as the summary for rule-labelled leads:** customers would see two styles of summary, and the city's abbreviations would remain.
- **Letting Claude decide every category:** it loses the predictability that ADR-009 chose rules for.
