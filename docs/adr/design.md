# Software design

Sep 30, 2026 · @Manager

## How it works

SiteStart is one Python app with one database, one dashboard and one scheduled job. The job runs every hour and starts whatever is due: on Sunday it builds a draft list for each customer; on Monday it sends the lists you approved. You review and approve on the dashboard. Nothing reaches a customer without your approval.

### Rules

1. **One language:** Python for the pipeline and the dashboard.
2. **One database:** all data lives in one Postgres database. No side spreadsheets.
3. **One screen:** everything you check or change is on the dashboard.
4. **One scheduled job:** `run_hourly.py` runs every hour and starts each program when it's due, using Pacific time, so daylight saving never shifts the schedule.
5. **No public endpoints:** the app pulls from Stripe, Tally and the reply inbox. Nothing outside calls in, so there are no webhooks to secure.
6. **You approve every send.**
7. **Rent everything else:** Stripe, Postmark, Tally, Google Workspace and Supabase. Build only the pipeline and the dashboard.

Why each of these choices was made, and what was rejected: Architecture decisions

## At a glance

&#91;embedded content: System overview · outside services, programs, database, dashboard\]

Outside services feed the programs; the programs read and write one database; the dashboard is your single window onto all of it. The only thing that leaves the system is the Monday email, and only after you approve it.

## The programs

Ten programs. Eight carry out workflow steps 1–12; `sync` and `health` run the business around them. `run_hourly.py` starts each one when it's due.

| Program | Steps | Job | Due (Pacific) |
| --- | --- | --- | --- |
| `collect` | 1–3 | Replace the CSLB snapshot; append new permit and contact rows from DataSF | Sunday 5 a.m., once a week |
| `match` | 4–5 | Give each permit a status: Lead, Waiting, Hold or Excluded | After `collect` |
| `label` | 6 | Add a category and summary: rules first, then Claude | After `match` |
| `enrich` | 7–8 | Add address, neighborhood, contractor activity and type; merge duplicates | After `label` |
| `build_lists` | 9 | Make one draft list per Trial or Active customer | After `enrich` |
| `check` | 10 | Flag problems; mark each list Ready or Needs review | After `build_lists` |
| `send` | 11 | Remind you, then email approved lists | Monday 6:30 a.m. to Tuesday 7 a.m. |
| `feedback` | 12 | Read replies and match them to customers | Every hour |
| `sync` | – | Update customers from Stripe and Tally | Every hour |
| `health` | – | Log every run; email you about problems | After every program |

### Rules for each program

- **`collect`**
  - Permit window: `issued_date` from Sunday through Saturday of the week just ended.
  - Permit and contact rows are appended, never edited. The newest row for each `permit_number` is the current version.
  - The CSLB table is replaced by each week's download.
  - If DataSF is unreachable, it retries every hour until Sunday 11 p.m.
- **`match`** processes this week's permits plus every permit still Waiting, and gives each one status:
  - **Lead:** contractor found, license active in CSLB, project value $25,000 or more, permit not cancelled, withdrawn or expired.
  - **Waiting:** no contractor yet. Re-checked each week; Excluded after 4 weeks.
  - **Hold:** contractor's license number not in the CSLB list. You resolve it on the Review tab; resolved leads join the next week's lists.
  - **Excluded:** fails a filter. The reason is saved.
- **`label`** uses only categories from the fixed list; anything else becomes Other. Your corrections are sent to Claude as examples.
- **`enrich`** recomputes each contractor's 12-month activity every week. It merges leads with the same contractor and address in the same week.
- **`build_lists`** applies each customer's ZIP codes, categories, minimum value, contractor type and excluded contractors. It drops leads already sent to that customer, sorts by value and keeps the top 25.
- **`check`** marks a list Needs review if it has fewer than 5 leads, a missing phone, an inactive license, a category not on the list, a lead outside the customer's ZIP codes, or a lead already sent. Otherwise the list is Ready. It also picks 5 random leads from the whole week for your spot-check.
- **`send`**
  - Monday 6:30 a.m.: emails you once if any list isn't approved.
  - From Monday 7 a.m.: each hourly run sends every Approved, unsent list through Postmark, with Excel and CSV attached and the reply-to address replies@yourdomain.
  - Tuesday 7 a.m.: lists still not approved become Skipped and appear in Needs attention.
- **`feedback`** reads replies@yourdomain (a Google Workspace inbox) through the Gmail API. It matches the sender's email to a customer and attaches the reply to that customer's latest sent list. Unmatched replies go to Needs attention.
- **`sync`**
  - Matches Stripe and Tally by email address. The Tally link in the welcome email pre-fills the checkout email.
  - Stripe status sets customer status: trialing → Trial; active → Active; past\_due → Active, plus "card failed" in Needs attention; canceled → Cancelled.
  - Only you set Paused, on the dashboard.
  - Trial and Active customers get lists; Paused and Cancelled customers don't.
  - Tally responses with an unknown email go to Needs attention.
- **`health`** emails you when a program fails, when the week's lead count is more than 40% below the 4-week average, or when a DataSF column the pipeline uses disappears.

## The dashboard

One web page, protected by a single password stored as a secret on the server. Five tabs plus a Settings page.

&#91;embedded content: Dashboard home screen layout · example numbers\]

The numbers are examples. You act on the highlighted panel; the rest is for glancing.

| Tab | Shows | You can |
| --- | --- | --- |
| This week (home) | Leads found, lists awaiting approval, paying customers, monthly revenue; the Needs attention list; each program's last run (green: OK, amber: finished with flags, red: failed); lead count against the last 8 weeks | Open any attention item; re-run a failed program |
| Review | This week's 5 spot-check leads, with links to the permit and the license; one card per list with its flags; leads on Hold | Approve a list; approve all Ready lists; skip a list this week; remove leads from a list; resolve a Hold lead |
| Customers | Status, plan, monthly amount, last list sent, last reply. Plan and payment come from Stripe and can't be edited here | Edit a customer's filters and excluded contractors; see past lists; pause or resume |
| Leads | Every lead ever found, searchable; Waiting permits; each contractor's permit history | Correct a category or summary; the correction is saved as an AI example |
| Replies | Replies newest first, matched to customer and list; tag totals for the week | Tag a reply: useful, wrong category, too small, outside area, already a customer, or other |
| Settings | Category list, AI instruction, default minimum value, email template, alert email address | Edit them |

**Needs attention** lists: lists in Needs review, Hold leads, Skipped lists, untagged or unmatched replies, unmatched Tally responses, failed runs and failed card payments.

## Your week

About 15 minutes plus 1 minute per customer list: roughly 35 minutes a week at 20 customers.

| When (Pacific) | Automatic | You |
| --- | --- | --- |
| Every hour | `sync` and `feedback` run | – |
| Sunday 5 a.m. | `collect` through `check` run in order (about 10 minutes) | – |
| Sunday, after 6 a.m. | Draft lists wait on the Review tab | Spot-check 5 leads, fix flagged lists, approve |
| Monday 6:30 a.m. | Reminder email if any list isn't approved | Approve or skip |
| Monday from 7 a.m. | `send` emails approved lists, including any approved later that day | – |
| Monday–Tuesday | Replies appear on the Replies tab | Tag each one (about 5 minutes) |
| Tuesday 7 a.m. | Unapproved lists become Skipped | – |
| Any time | `health` emails you about a problem | Fix it, then re-run the program |

## Data model

Eleven tables in one database.

| Table | One row per | Key fields | Written by |
| --- | --- | --- | --- |
| `permits` | City permit row, appended | permit\_number, issued\_date, status, description, estimated\_cost, revised\_cost, address fields, zipcode, neighborhood, pulled\_at | `collect` |
| `contacts` | City contact row, appended | permit\_number, role, firm\_name, license1, license2, from\_date, to\_date, pulled\_at | `collect` |
| `contractors` | CSLB license, replaced weekly | license\_number, business\_name, phone, address, status, classifications, list\_date | `collect` |
| `leads` | Permit evaluated by `match` | permit numbers, license\_number, status, reason, week, value, category, summary, label\_source, address, neighborhood, activity, contractor\_type | `match`, `label`, `enrich`, dashboard |
| `customers` | Customer | name, emails, stripe\_id, status (Trial, Active, Paused, Cancelled), plan, ZIP codes, categories, minimum value, contractor type, excluded licenses | `sync`, dashboard |
| `lists` | Customer per week | customer, week, status (Draft, Ready, Needs review, Approved, Sent, Skipped), flags, approved\_at, sent\_at | `build_lists`, `check`, dashboard, `send` |
| `list_items` | Lead on a list | list, lead, position | `build_lists`, dashboard |
| `replies` | Reply | customer, list, text, tag, received\_at | `feedback`, dashboard |
| `runs` | Program run | program, started, finished, status, row counts, error | every program |
| `label_examples` | Your label correction | description, category, summary | dashboard |
| `settings` | Setting | name, value | dashboard |

A lead counts as already sent to a customer if it appears on one of that customer's lists with status Sent. No separate log is needed.

## Tech stack

| Part | Choice | Cost per month |
| --- | --- | --- |
| Language | Python 3.12 | Free |
| Dashboard | Streamlit (the interface is written in plain Python) | Free |
| Database | Supabase Postgres; upgrade to Pro for daily backups once customers pay | $0, then $25 |
| Hosting | Render: one web service for the dashboard, one hourly cron job | About $8–25 |
| AI | Claude API, small fast model | $10–40 |
| Sending email | Postmark, with your domain verified (DKIM and Return-Path records) | $15 |
| Reply inbox | replies@yourdomain in Google Workspace, read through the Gmail API | Included in Workspace |
| Payments and forms | Stripe and Tally | Stripe fees only |
| Code | Private GitHub repository | Free |
| **Total** |  | **About $35–105** |

API keys and the dashboard password are stored as environment variables on Render, never in the code.

## Folder layout

Code is grouped by feature, so everything for one part of the business lives in one folder.

```
SiteStart/
├── README.md                    setup, running and deploying
├── pyproject.toml               dependencies and tool settings
├── .env.example                 every environment variable the app needs, without values
├── docs/adr/                    architecture decision records, one numbered file each
├── migrations/                  numbered database schema changes
├── scripts/
│   └── backfill_history.py      one-time load of 3 years of permits and contacts
├── src/SiteStart/
│   ├── core/                    shared foundations
│   │   ├── config.py            reads keys and the password from environment variables
│   │   ├── database.py          connection and transactions
│   │   ├── models.py            the 11 table definitions
│   │   ├── settings_store.py    reads and writes the settings table
│   │   └── clock.py             Pacific time and week boundaries
│   ├── integrations/            the only code that calls outside services
│   │   ├── datasf.py
│   │   ├── cslb.py
│   │   ├── claude.py
│   │   ├── postmark.py
│   │   ├── gmail.py
│   │   ├── stripe.py
│   │   └── tally.py
│   ├── ingestion/               steps 1–3
│   │   ├── collect.py           program: collect
│   │   └── repository.py        permits, contacts and contractors tables
│   ├── leads/                   steps 4–8
│   │   ├── match.py             program: match
│   │   ├── label.py             program: label
│   │   ├── label_rules.py       rule-based categories
│   │   ├── enrich.py            program: enrich, including duplicate merging
│   │   └── repository.py        leads and label_examples tables
│   ├── lists/                   steps 9–11
│   │   ├── build_lists.py       program: build_lists
│   │   ├── check.py             program: check
│   │   ├── send.py              program: send
│   │   ├── export.py            Excel and CSV files
│   │   ├── templates/           list and reminder emails
│   │   └── repository.py        lists and list_items tables
│   ├── feedback/                step 12
│   │   ├── read_replies.py      program: feedback
│   │   └── repository.py        replies table
│   ├── customers/
│   │   ├── sync.py              program: sync
│   │   ├── status_rules.py      Stripe status to customer status; who gets lists
│   │   └── repository.py        customers table
│   ├── monitoring/
│   │   ├── health.py            program: health
│   │   └── repository.py        runs table
│   ├── scheduler/
│   │   └── run_hourly.py        the only scheduled job; starts whatever is due
│   └── dashboard/
│       ├── app.py               password, navigation, page layout
│       ├── pages/               this_week, review, customers, leads, replies, settings
│       └── components/          shared tables, cards and status dots
└── tests/
    ├── unit/                    mirrors src/SiteStart, one folder per feature
    ├── integration/             full pipeline run on saved sample data
    └── fixtures/                saved DataSF and CSLB samples
```

### Organizing rules

1. **One program, one file, one `run()` function.** `run_hourly.py` only decides what's due and calls those functions.
2. **Only `integrations/` calls outside services.** Changing a vendor touches one file.
3. **Each table has one owner.** Only that feature's `repository.py` reads and writes it; other code calls the repository's functions.
4. **Imports point one way:**

| Folder | May use |
| --- | --- |
| `dashboard`, `scheduler` | Any feature |
| `monitoring` | `ingestion`, `leads`, `lists`, `customers` (read only) |
| `feedback` | `lists`, `customers` |
| `lists` | `leads`, `customers` |
| `leads` | `ingestion` |
| `ingestion`, `customers` | No other feature |
| Every folder | `core`, `integrations` |

5. **No keys in code.** Everything secret comes from environment variables; `.env.example` lists their names.
6. **Schema changes only through `migrations/`.** Never edit the database by hand.
7. **Tests mirror the code.** Every feature folder has a matching folder under `tests/unit/`.

8) **Record every significant decision.** Anything that changes the stack, the data model, an outside service or these rules gets a new numbered file in `docs/adr/` before the code changes.

## Build order

| Stage | Ready by | Build | Effort |
| --- | --- | --- | --- |
| A. MVP | Fri Oct 23 | Supabase database; `collect`, `match`, `label`, `enrich` and `build_lists` run by one command and write each customer's Excel file and email table. You check and send by hand. | 14–18 hours |
| B. Automated core | Sun Nov 15 | `check`, `send`, `sync`, `health` and `run_hourly.py` on Render; Postmark domain verified; dashboard tabs This week, Review and Customers, plus Settings | 20–25 hours |
| C. Full dashboard | Fri Dec 18 | `feedback` and the reply inbox; Leads and Replies tabs; label corrections; lead-count trend | 10–15 hours |

About 45–60 hours in total. Until stage C, replies arrive in your normal inbox.
