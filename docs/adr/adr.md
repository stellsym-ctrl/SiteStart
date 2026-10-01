# Architecture decisions

Sep 30, 2026 · @Manager

## How decision records work

Each architecture decision record (ADR) states one decision, why it was made, what it costs, and what was rejected. Thirteen decisions are recorded so far, all accepted on September 30, 2026.

- **Where they live:** one file per decision in `docs/adr/`, named `NNNN-short-title.md` (for example `0004-one-hourly-job.md`). This tab mirrors those files.
- **When to write one:** before changing the stack, the data model, an outside service or the organizing rules.
- **Statuses:** Proposed → Accepted, or Rejected. An accepted ADR is never edited; a new ADR replaces it, and the old one is marked "Superseded by ADR-NNN."

## Index

| ADR | Decision | Status |
| --- | --- | --- |
| 001 | One Python app, not separate services | Accepted |
| 002 | One Postgres database on Supabase | Accepted |
| 003 | Streamlit for the dashboard | Accepted |
| 004 | One hourly job that decides what's due, in Pacific time | Accepted |
| 005 | Pull from outside services; no public endpoints | Accepted |
| 006 | A person approves every list before it's sent | Accepted |
| 007 | City data is stored append-only | Accepted |
| 008 | A weekly CSLB snapshot instead of one-by-one lookups | Accepted |
| 009 | Rules first, then Claude, with a fixed category list | Accepted |
| 010 | Sell only government-record fields about contractors | Accepted |
| 011 | A weekly batch of issued permits, Sunday to Saturday | Accepted |
| 012 | Feature folders, one owner per table, one-way imports | Accepted |
| 013 | Managed services for hosting and email | Accepted |

## Decisions

### ADR-001: One Python app, not separate services

- **Context:** One part-time founder builds and runs the product. The load is a few hundred permits and under 100 customers a week.
- **Decision:** A single Python application organized in feature folders.
- **Consequences:** One codebase, one deploy, simple debugging. A feature can be split out later if it ever needs to scale on its own.
- **Rejected:** Separate services or serverless functions per program: more moving parts and no benefit at this size.

### ADR-002: One Postgres database on Supabase

- **Context:** Every program and the dashboard share permits, leads, customers and lists.
- **Decision:** One hosted Postgres database on Supabase: free tier at first, Pro ($25/month, daily backups) once customers pay.
- **Consequences:** One source of truth that every feature can query. Depends on Supabase's availability.
- **Rejected:** Spreadsheets (no reliable joins or history), SQLite on the server (lost when the host restarts), a self-managed database (maintenance work).

### ADR-003: Streamlit for the dashboard

- **Context:** The dashboard has one user, the founder, and needs tables, charts, buttons and forms.
- **Decision:** Build it in Streamlit, in Python, protected by one password stored as a secret.
- **Consequences:** No separate frontend or second language. Not suitable for a customer-facing app; a customer portal would need its own ADR.
- **Rejected:** A React frontend with an API (twice the code), internal-tool builders such as Retool (monthly cost, logic outside the codebase).

### ADR-004: One hourly job that decides what's due, in Pacific time

- **Context:** Render schedules jobs in UTC, so fixed schedules shift by an hour with daylight saving. Late approvals on Monday must still send.
- **Decision:** One cron job, `run_hourly.py`, runs every hour; the code checks Pacific time and the database to decide which programs are due.
- **Consequences:** One schedule to manage; daylight saving and late approvals handled in code. Each program must be safe to call when it has nothing to do.
- **Rejected:** One cron entry per program (many schedules, daylight saving errors), a task queue (unneeded infrastructure).

### ADR-005: Pull from outside services; no public endpoints

- **Context:** Stripe, Tally and email replies can push updates through webhooks, but every webhook is a public URL to secure and monitor.
- **Decision:** `sync` and `feedback` pull from Stripe, Tally and the Gmail API every hour.
- **Consequences:** Nothing to attack from outside, and no missed webhook to debug. Updates arrive up to an hour late, which is fine for a weekly product.
- **Rejected:** Webhooks from Stripe and Tally, and Postmark inbound email (each needs a public endpoint).

### ADR-006: A person approves every list before it's sent

- **Context:** A wrong lead or a broken list damages trust with small business customers, and customer data comes from changing public sources.
- **Decision:** Lists are created as drafts. Only lists you approve on the dashboard are sent; unapproved lists are skipped after Tuesday 7 a.m.
- **Consequences:** About 15 minutes a week plus 1 minute per list. Revisit when the error rate has been near zero for 3 months.
- **Rejected:** Fully automatic sending (one bad week reaches every customer).

### ADR-007: City data is stored append-only

- **Context:** Since December 10, 2024, the city's contacts dataset publishes only new and updated rows each week; older rows aren't republished.
- **Decision:** Permit and contact rows are appended with a pull timestamp and never edited or deleted. The newest row per permit number is the current version.
- **Consequences:** Full history is kept, and contractor activity counts stay correct. Storage grows slowly, a few hundred megabytes over years.
- **Rejected:** Overwriting with each pull, which would lose contacts the city no longer republishes.

### ADR-008: A weekly CSLB snapshot instead of one-by-one lookups

- **Context:** Each lead needs the contractor's license status and phone. The state publishes a free downloadable list with both.
- **Decision:** `collect` downloads the CSLB list weekly and replaces the `contractors` table; `match` joins on license number.
- **Consequences:** No scraping and no per-lead requests. Status can be up to a week old, so the Review tab spot-checks licenses with CSLB's instant license check.
- **Rejected:** Automated lookups on the CSLB website (slower, and possibly against its terms).

### ADR-009: Rules first, then Claude, with a fixed category list

- **Context:** Customers filter leads by project category, so labels must be consistent. AI costs money and can make things up.
- **Decision:** Simple rules label what they can; Claude labels the rest. Only categories on the fixed list are accepted; anything else becomes Other. Your corrections are fed back as examples.
- **Consequences:** Predictable labels and low cost (about $10–40 a month). Adding a category is a settings change plus a new example.
- **Rejected:** AI only (inconsistent and costlier), rules only (miss too much free-text detail), free-form AI labels (unfilterable).

### ADR-010: Sell only government-record fields about contractors

- **Context:** California requires data brokers to register ($6,000 a year, rising to $9,500 in 2027) and process deletion requests. Information lawfully available from government records is treated differently from personal information.
- **Decision:** Every field sold comes from city permit records or the CSLB list. No homeowner or owner names, no emails or phones from other sources. Confirmed in writing by a lawyer before the first sale.
- **Consequences:** Likely outside the data broker rules and simple to explain. Leads can't include extras such as contractor emails.
- **Rejected:** Enriching leads from websites or social profiles; selling homeowner leads.

### ADR-011: A weekly batch of issued permits, Sunday to Saturday

- **Context:** Customers want one list a week. Issued permits mean fees are paid and work is about to start. The city loads permit data nightly and contacts weekly.
- **Decision:** The pipeline runs Sunday at 5 a.m. on permits with an `issued_date` in the week just ended, Sunday to Saturday. Permits without a contractor wait up to 4 weeks.
- **Consequences:** One predictable run, and time for you to review before Monday. A lead can be up to 8 days old when it arrives.
- **Rejected:** Daily runs and alerts (more review work, little extra value for weekly buyers), filed permits instead of issued ones (many never go ahead).

### ADR-012: Feature folders, one owner per table, one-way imports

- **Context:** The code must stay easy to change as cities, customers and features are added.
- **Decision:** Code is grouped by feature. Only `integrations/` calls outside services. Each table is read and written only through its owning feature's `repository.py`. Imports follow the table in the Folder layout section.
- **Consequences:** A change usually touches one folder; a vendor change touches one file. Cross-feature work goes through repository functions instead of direct queries.
- **Rejected:** Organizing by file type (models, services, views), and allowing any code to query any table.

### ADR-013: Managed services for hosting and email

- **Context:** One person runs the business; server and mail maintenance would take time away from customers.
- **Decision:** Render hosts the dashboard and the hourly job. Postmark sends email from your verified domain. Replies go to replies@yourdomain in Google Workspace, read through the Gmail API.
- **Consequences:** About $35–105 a month in total, with no servers to patch and good email delivery. Moving off one of these means changing one file in `integrations/` and the deploy settings.
- **Rejected:** A self-managed server, sending through Gmail directly (sending limits, weaker delivery), Postmark inbound email (needs a public endpoint, see ADR-005).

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
