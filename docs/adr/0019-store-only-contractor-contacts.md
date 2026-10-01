# ADR-019: Store only contractor contacts, without personal names

Status: Accepted
Date: 2026-09-30

## Context
The DataSF contacts dataset lists everyone on a permit: contractor, architect, engineer, designer, authorized agent, expediter, project contact, payor and lessee. The product uses only the contractor row.

The other rows carry personal data we never use. `first_name`, `last_name` and the `agent_*` fields hold individuals' names and home addresses. On payor and project contact rows, `firm_name` is often a homeowner or a family trust. ADR-010 rules out selling homeowner names, and holding data we never use adds risk without any benefit.

## Decision
`collect` asks DataSF only for rows with role `contractor`. It requests and stores only these fields: contact id, `pts_agent_id`, permit number, role, firm name and address, `license1`, `license2`, `from_date`, `to_date` and `data_as_of`. First names, last names and agent addresses are never requested or stored, and the `contacts` table has no columns for them. This narrows the contact rows covered by ADR-018 to contractor rows.

## Consequences
The database holds no homeowner names. The `contacts` table is about a third of the size it would otherwise be: 289 of 796 contact rows in the week of Sep 20–26, 2026. A future feature that needs other roles, such as architects, would need a new ADR and a backfill. DataSF keeps the full history, so a backfill would be possible.

## Rejected alternatives
- **Store every role:** it keeps personal data the product never uses.
- **Store every role with the name columns removed:** `firm_name` on payor rows still holds homeowner names.
