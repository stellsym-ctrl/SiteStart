# ADR-012: Feature folders, one owner per table, one-way imports

Status: Accepted
Date: 2026-09-30

## Context
The code must stay easy to change as cities, customers and features are added.

## Decision
Code is grouped by feature. Only `integrations/` calls outside services. Each table is read and written only through its owning feature's `repository.py`. Imports follow the table in the Folder layout section of the Software design document:

| Folder | May use |
| --- | --- |
| `dashboard`, `scheduler` | Any feature |
| `monitoring` | `ingestion`, `leads`, `lists`, `customers` (read only) |
| `feedback` | `lists`, `customers` |
| `lists` | `leads`, `customers` |
| `leads` | `ingestion` |
| `ingestion`, `customers` | No other feature |
| Every folder | `core`, `integrations` |

## Consequences
A change usually touches one folder; a vendor change touches one file. Cross-feature work goes through repository functions instead of direct queries.

## Rejected alternatives
- Organizing by file type (models, services, views).
- Allowing any code to query any table.
