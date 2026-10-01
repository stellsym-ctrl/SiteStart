# ADR-010: Sell only government-record fields about contractors

Status: Accepted
Date: 2026-09-30

## Context
California requires data brokers to register ($6,000 a year, rising to $9,500 in 2027) and process deletion requests. Information lawfully available from government records is treated differently from personal information.

## Decision
Every field sold comes from city permit records or the CSLB list. No homeowner or owner names, no emails or phones from other sources. Confirmed in writing by a lawyer before the first sale.

## Consequences
Likely outside the data broker rules and simple to explain. Leads can't include extras such as contractor emails.

## Rejected alternatives
- Enriching leads from websites or social profiles.
- Selling homeowner leads.
