# ADR-009: Rules first, then Claude, with a fixed category list

Status: Accepted
Date: 2026-09-30

## Context
Customers filter leads by project category, so labels must be consistent. AI costs money and can make things up.

## Decision
Simple rules label what they can; Claude labels the rest. Only categories on the fixed list are accepted; anything else becomes Other. Your corrections are fed back as examples.

## Consequences
Predictable labels and low cost (about $10–40 a month). Adding a category is a settings change plus a new example.

## Rejected alternatives
- AI only: inconsistent and costlier.
- Rules only: miss too much free-text detail.
- Free-form AI labels: unfilterable.
