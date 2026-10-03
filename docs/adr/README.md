# Architecture decision records

Each architecture decision record (ADR) states one decision, why it was made, what it costs, and
what was rejected.

- **Where they live:** one file per decision in this folder, named `NNNN-short-title.md`.
- **When to write one:** before changing the stack, the data model, an outside service or the
  organizing rules.
- **Statuses:** Proposed → Accepted, or Rejected. An accepted ADR is never edited; a new ADR
  replaces it, and the old one is marked "Superseded by ADR-NNN."

## Index

| ADR | Decision | Status |
| --- | --- | --- |
| [001](0001-one-python-app.md) | One Python app, not separate services | Accepted |
| [002](0002-one-postgres-database-on-supabase.md) | One Postgres database on Supabase | Accepted |
| [003](0003-streamlit-dashboard.md) | Streamlit for the dashboard | Accepted; password superseded by ADR-030 |
| [004](0004-one-hourly-job.md) | One hourly job that decides what's due, in Pacific time | Accepted |
| [005](0005-pull-no-public-endpoints.md) | Pull from outside services; no public endpoints | Accepted |
| [006](0006-person-approves-every-list.md) | A person approves every list before it's sent | Accepted |
| [007](0007-append-only-city-data.md) | City data is stored append-only | Superseded by ADR-018 |
| [008](0008-weekly-cslb-snapshot.md) | A weekly CSLB snapshot instead of one-by-one lookups | Accepted |
| [009](0009-rules-then-claude-fixed-categories.md) | Rules first, then Claude, with a fixed category list | Accepted |
| [010](0010-government-record-fields-only.md) | Sell only government-record fields about contractors | Accepted |
| [011](0011-weekly-batch-of-issued-permits.md) | A weekly batch of issued permits, Sunday to Saturday | Accepted |
| [012](0012-feature-folders-one-way-imports.md) | Feature folders, one owner per table, one-way imports | Accepted |
| [013](0013-managed-hosting-and-email.md) | Managed services for hosting and email | Accepted |
| [014](0014-sqlalchemy-core-and-alembic.md) | SQLAlchemy Core and Alembic for database access and migrations | Proposed |
| [015](0015-project-value-is-revised-cost.md) | A permit's project value is its revised cost | Accepted |
| [016](0016-owner-builder-permits-excluded.md) | Owner-builder permits are excluded | Accepted |
| [017](0017-only-issued-and-reinstated-permits.md) | Only issued and reinstated permits can become leads | Accepted |
| [018](0018-append-only-with-primary-address-version.md) | City data is append-only; a permit's current version is its newest primary-address row | Accepted |
| [019](0019-store-only-contractor-contacts.md) | Store only contractor contacts, without personal names | Accepted |
| [020](0020-active-license-is-clear-and-unexpired.md) | A license is active when its CSLB status is CLEAR and it hasn't expired | Accepted |
| [021](0021-contractor-type-general-or-specialty.md) | Contractor type is General or Specialty, from CSLB classifications | Accepted |
| [022](0022-collect-refreshes-five-weeks.md) | Each collect run refreshes the batch week and the 4 weeks before it | Accepted |
| [023](0023-cslb-fallback-to-recent-snapshot.md) | If the CSLB download fails, keep a snapshot up to 14 days old and flag the run | Accepted |
| [024](0024-waiting-and-hold-rechecked-leads-final.md) | Waiting and Hold permits are rechecked for 4 weeks; Leads and Excluded are final | Accepted |
| [025](0025-duplicate-leads-same-contractor-and-street-address.md) | A contractor's leads at the same street address in the same week become one lead | Accepted |
| [026](0026-merged-lead-value-is-the-sum.md) | A merged lead's value is the sum of its permits' values | Accepted |
| [027](0027-enrich-runs-before-label.md) | enrich runs before label | Accepted |
| [028](0028-claude-writes-every-summary.md) | Claude writes every lead's summary; rules decide the category where they match | Accepted |
| [030](0030-owner-only-google-sign-in.md) | Owner-only Google sign-in, with server-side sessions | Accepted |

## Template for new decisions

```markdown
# ADR-NNN: [Decision in a few words]

Status: Proposed | Accepted | Rejected | Superseded by ADR-NNN
Date: YYYY-MM-DD

## Context
What problem or constraint forces a decision now.

## Decision
What we will do, stated plainly.

## Consequences
What gets easier, what gets harder, and what it costs.

## Rejected alternatives
Each option considered and why it lost.
```
