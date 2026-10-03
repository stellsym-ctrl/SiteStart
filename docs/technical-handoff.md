# Technical handoff

Last updated: 2026-10-02, after the full-pipeline test (first part of A9) and the sign-in core (ADR-030).

This page is for an engineer picking up SiteStart mid-build. It covers what exists, how to run
it, the decisions made since the design, and what to build next. Update it when you finish a
piece of work.

## In one paragraph

SiteStart sells San Francisco contractors' new building permits as weekly lead lists. Every
Sunday a pipeline pulls the week's issued permits from DataSF, matches them to licensed
contractors in the state's CSLB list, labels and enriches them, and builds one draft list per
customer. The founder approves each list on a Streamlit dashboard, and approved lists are emailed
on Monday. The system is one Python app, one Postgres database on Supabase and one hourly job.

## Where things stand

| Stage | Due | State |
| --- | --- | --- |
| A. MVP: pipeline run by one command, lists sent by hand | Fri Oct 23 | **In progress.** The whole pipeline runs by one command, writes customers' files and is tested end to end; only the first live run on Supabase remains (the rest of A9) |
| B. Automated core: scheduling, checks, sending, Stripe/Tally sync, main dashboard tabs | Sun Nov 15 | Not started |
| C. Full dashboard: replies, Leads and Replies tabs | Fri Dec 18 | Not started |

**Done:**
- The project skeleton, with feature folders and import rules enforced by import-linter.
- A data check against live DataSF and CSLB data, with real samples saved as test fixtures.
- `core/`: config, database, clock, the 12 table definitions and the settings store.
- Migration `0001`.
- Tests on real Postgres, and CI.
- ADR-014 to ADR-021.
- `integrations/`: the DataSF, CSLB and Claude clients, tested offline. DataSF and CSLB are
  also checked against the live services; the live Claude check needs an API key.
- `collect` (A4), the 3-year backfill (A5), and the single command `run_week` with run logging
  (the first part of A8). A real backfill ran locally: 71,444 permit rows and 66,994 contractor
  contacts in 4 minutes. A real `collect` then ran end to end in 25 seconds,
  loading 245,529 licenses. The local database, with 3 years of history and the CSLB table, is
  115 MB.

- `match` (first part of A6): on 2026-10-01's data, the week of Sep 20–26 gives 121 Leads,
  4 Waiting, 0 Hold and 172 Excluded.
- `enrich` and `label` (rest of A6). On the same week, `enrich` merges 6 groups and leaves 112
  leads with address, contractor name, phone, type and 52-week activity. Without an API key,
  `label`'s keyword rules categorize 63 of them and the run is flagged until Claude can write
  the summaries. `run_week` runs `collect`, `match`, `enrich`, `label`.
- A draft category list for the founder to edit (`docs/categories.md`), and 198 hand-labelled
  permits (`tests/fixtures/labels/reference_set.csv`) that the keyword rules are tested against.

- Customers, `build_lists`, the export and `mark_sent` (A7, rest of A8). With three made-up
  customers, the week of Sep 20–26 gives lists of 25, 7 and 6 leads, written as Excel, CSV and
  an email table to `output/2026-09-20/`.

- The full-pipeline test (first part of A9): `run_week` runs every program in order on the
  sample week, with only DataSF, CSLB and Claude faked. It also checks that running the week
  again changes nothing, that lists are still built while Claude is down, and that a new database
  waits for CSLB.

- Owner-only Google sign-in (ADR-030), without the dashboard around it: the Google client,
  server-side sessions in a new `sessions` table (migration `0004`), and the four sign-in
  settings. Sunday's framework test wires its routes into Streamlit and NiceGUI.

**Not started:** the first live run on Supabase (rest of A9). It needs the Supabase project and,
for summaries, the Anthropic API key.

## Read these first

1. [design.md](design.md): the Software design, covering programs, dashboard, data model and build
   order. It is the spec, but two of its lines are out of date (see Open items).
2. [adr/README.md](adr/README.md): the 29 architecture decisions (ADR-029 is reserved for the dashboard framework). ADR-014 onward were made during the
   build and refine the design.
3. [data-sources.md](data-sources.md): what DataSF and CSLB actually return, their quirks, and a
   dry run of last week's permits through the `match` rules.
4. [CHANGELOG.md](../CHANGELOG.md): what changed and when.
5. [dashboard-brief.md](dashboard-brief.md): notes and open questions for designing the dashboard
   (Stage B and C).

## Setup

These steps were checked on macOS with Homebrew. Python 3.12 is required.

```sh
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env          # fill in values as each stage needs them
brew install postgresql@17    # or any running Postgres; database tests need one
```

| Check | Command |
| --- | --- |
| Tests (298, about 20 seconds; live tests skipped) | `pytest` |
| Just the full-pipeline test | `pytest tests/integration` |
| Load customers from a CSV | `python scripts/load_customers.py customers.csv` |
| Mark a week's lists sent after emailing them | `python -m sitestart.scheduler.mark_sent --week 2026-09-20` |
| Live checks against DataSF, CSLB and Claude (about 2 minutes; Claude needs `ANTHROPIC_API_KEY`) | `RUN_LIVE=1 pytest -m live` |
| Lint and format | `ruff check .` and `ruff format .` |
| Import rules (ADR-012) | `lint-imports` |
| Print the schema SQL without a database | `alembic upgrade head --sql` |
| Apply migrations to `DATABASE_URL` | `alembic upgrade head` |
| Run the Sunday sequence for a week | `python -m sitestart.scheduler.run_week --week 2026-09-20` |
| Load 3 years of history (about 4 minutes, rerunnable) | `python scripts/backfill_history.py` |

Database tests create a scratch database on the server named in `TEST_DATABASE_URL` (default: the
local server), migrate it and drop it afterwards. Each test runs in a transaction that is rolled
back. Without a reachable server, the database tests skip locally but fail in CI.

## Repository and access

| What | Where | Notes |
| --- | --- | --- |
| Code | GitHub `stellsym-ctrl/SiteStart` (private), branch `main` | Pushes use HTTPS through the `gh` CLI login. The local SSH key isn't registered with this account |
| CI | GitHub Actions, `.github/workflows/ci.yml` | Runs ruff, lint-imports and pytest against a Postgres 17 service on every push and pull request |
| Database | Supabase | **Not created yet.** Use the Session pooler connection string as `DATABASE_URL` |
| Local Postgres | Homebrew `postgresql@14` on the founder's Mac | Supabase runs 15 or later and CI runs 17; nothing used so far differs between them. A local `sitestart_dev` database holds the 3-year backfill; use `DATABASE_URL=postgresql:///sitestart_dev` |
| Secrets | `.env` locally, Render's Environment tab in production | `.env.example` lists every variable, and a test keeps it in step with `core/config.py` |

## What's built

| Path | What it does |
| --- | --- |
| `src/sitestart/core/config.py` | Reads environment variables into a `Config`. `require(name)` raises an error that names the missing variable |
| `src/sitestart/core/database.py` | `make_engine` and `get_engine` connect to Postgres with psycopg 3 and prepared statements off, which Supabase's pooler needs. `transaction()` commits, or rolls back if an error is raised |
| `src/sitestart/core/clock.py` | Pacific time: `now()`, `to_pacific()` and `at(day, hour)`. `Week` is a Sunday-to-Saturday week; `Week.just_ended(now)` is the week a Sunday run collects |
| `src/sitestart/core/models.py` | The 12 tables as SQLAlchemy Core `Table`s, plus the allowed status values (`LEAD_STATUSES`, `LIST_STATUSES` and so on) |
| `src/sitestart/core/settings_store.py` | `get`, `get_all` and `save` for the settings table, which holds JSON values. Unknown setting names raise an error. Defaults include the draft category list and the labelling instruction (`DRAFT_CATEGORIES`, `DRAFT_AI_INSTRUCTION`) |
| `migrations/` | Alembic, configured in `pyproject.toml` (there is no `alembic.ini`). `0001` creates the first 11 tables |
| `src/sitestart/integrations/datasf.py` | `fetch_permits_issued(first_day, last_day)`, `fetch_contractor_contacts(permit_numbers)` and `missing_columns(dataset)`. Returns `PermitRow` and `ContactRow` records whose fields match the permits and contacts tables. Pages 50,000 rows at a time; retries throttling and outages, then raises `DataSFUnavailable` |
| `src/sitestart/integrations/cslb.py` | `download_license_master(dest)` streams the 78 MB file to disk and rejects error pages and truncated downloads; `read_licenses(path)` yields `LicenseRow` records one at a time, with classifications normalized. Errors: `CSLBUnavailable` (retry later), `CSLBFormatChanged` (needs a code change) |
| `src/sitestart/integrations/claude.py` | `label_permit(description, categories, instruction, examples)` returns a `Label`: a category from the list or "Other", a one-line summary, a `refused` flag and token counts. Uses `claude-haiku-4-5` with a JSON schema whose category enum is the configured list plus Other, and re-checks the answer (ADR-009). The instruction, categories and examples form a cached system prompt (Haiku only caches from 4,096 tokens). Errors: `ClaudeUnavailable` (connection, 429, 5xx, 529 after the SDK's 4 retries), `ClaudeError` (anything else) |
| `src/sitestart/core/outcome.py` | `Outcome`: what a program returns: row counts, flags that turn the run amber, and notes that are printed but not stored (such as Hold permits). Status is OK or Flagged |
| `src/sitestart/ingestion/repository.py` | Writes: `add_permits` and `add_contacts` append and skip versions already stored, returning how many were new; `replace_contractors` empties the table and bulk-loads (COPY) in the caller's transaction. Reads (ADR-018): `current_permits_issued`, `current_permits`, `current_contractor_contacts`, `licenses`, `contractors_list_date` |
| `src/sitestart/ingestion/collect.py` | Program `collect`: `run(week)` checks DataSF's columns, pulls the batch week and the 4 weeks before it with their contractor contacts (ADR-022), stores them, then replaces the CSLB snapshot, keeping one up to 14 days old and flagging the run if CSLB fails (ADR-023) |
| `src/sitestart/ingestion/backfill.py` and `scripts/backfill_history.py` | History, a month at a time, each month committed separately so a stopped backfill can be rerun |
| `src/sitestart/leads/repository.py` | For `match`: `Evaluation`, `statuses`, `open_permit_numbers`, `save_evaluations` (never changes a Lead or Excluded row, ADR-024). For `enrich`: `Enrichment`, `week_leads`, `save_enrichment`, `merge_leads` (the only status change after `match`). For `label`: `Labelling`, `leads_to_label` (summary missing), `save_labels`, `label_examples` |
| `src/sitestart/leads/match.py` | Program `match`: `run(week)` evaluates the week's new permits plus every Waiting or Hold permit. `evaluate()` holds the rules (see the conventions below); `pick_contractor`, `normalize_license` and `project_value` are its helpers. Refuses to run without a CSLB snapshot |
| `src/sitestart/leads/enrich.py` | Program `enrich`: fills in each of the week's Leads (`format_address`, `contractor_type`, 52-week activity from `ingestion.repository.contractor_activity`) and merges duplicates (`street_key`, `plan_merges`; ADR-025, ADR-026). Prints each merge |
| `src/sitestart/leads/label_rules.py` | The keyword rules: ordered, first match wins, each with optional `unless` (holds back mixed jobs) and `within` (keyword must appear early). "Other" is always allowed. Tested against the reference set: at least 95% right, at least 60% labelled |
| `src/sitestart/leads/label.py` | Program `label`: rules decide the category where they match, Claude writes every summary and decides the rest (ADR-028). Claude unavailable or no key: rule categories kept, summaries wait, run flagged. Refusals get an empty summary so they aren't retried |
| `src/sitestart/customers/repository.py` and `csv_import.py` | `CustomerRecord`, `save_customer` (adds or updates by first email), `customer_by_email`, `customers_receiving_lists` (Trial and Active), `customers_by_id`; `read_customers` reads and checks the CSV, naming the row of any problem. Stripe and Tally sync replace the CSV in Stage B |
| `src/sitestart/lists/repository.py` | `save_draft` (creates or rebuilds a Draft; leaves later statuses alone), `sent_lead_ids`, `week_lists`, `list_lead_ids`, `mark_sent` |
| `src/sitestart/lists/build_lists.py` | Program `build_lists`: `wanted()` applies a customer's filters (blank means no filter; their minimum can only raise the default), `choose()` drops sent leads, sorts by value then activity, keeps 25. Writes files in Stage A and notes small lists and unlabelled leads |
| `src/sitestart/lists/export.py` | The 14 columns customers receive (government-record fields only, ADR-010), `contractor_name()` casing, Excel with dollar format and links to the city's permit page, CSV, and the HTML email table (top 10) |
| `src/sitestart/scheduler/mark_sent.py` | Marks a week's lists Sent, for all customers or one by email |
| `src/sitestart/monitoring/repository.py` | `start_run`, `finish_run`, `fail_run` for the runs table |
| `src/sitestart/scheduler/run_week.py` | The single command. Runs the programs in `PROGRAMS` in order for one week, records each run, stops at the first failure. `run_hourly` will reuse `run_week()` in Stage B |
| `migrations/versions/0002_*`, `0003_*`, `0004_*` | Add `runs.flags`; `leads.issued_date` (copied by `enrich`, because `lists` may not read permits); the `sessions` table |
| `src/sitestart/integrations/google_signin.py` | `authorization_url` (scopes `openid email` only, PKCE), `exchange_code`, and `verify_id_token`: signature against Google's keys (fetched with httpx2 and cached, refetched at most once a minute for an unknown key id), issuer, audience, expiry, nonce and `email_verified`. Returns the email in lowercase. Errors: `GoogleUnavailable`, `GoogleSignInError` |
| `src/sitestart/dashboard/auth.py` | The sign-in steps a framework calls: `start_sign_in` (Google URL plus a signed 10-minute state cookie), `finish_sign_in` (checks state, nonce and `OWNER_EMAIL`, starts a 12-hour session), `signed_in`, `sign_out`. `SignInRefused` carries "This account doesn't have access."; cookie names and `COOKIE_OPTIONS` (Secure, HttpOnly, SameSite=Lax) are here |
| `src/sitestart/dashboard/repository.py` | The sessions table: `create_session`, `is_live`, `revoke_session`. Only an HMAC of the session id is stored |
| `tests/fakes.py` | Shared saved samples and fake DataSF, CSLB, Claude and Google services (`FakeGoogle` signs ID tokens with a test key), imported as `from fakes import ...` |
| `tests/conftest.py` | The `engine` fixture (per session), `conn` (rolled back after each test), `committing_engine` (for code that commits its own transactions; empties every table afterwards) and `alembic_cfg`. Skips tests marked `live` unless `RUN_LIVE=1` |
| `tests/unit/core/` | Tests for every `core` module, including one that the models match the migrations and one that downgrading and upgrading works |
| `tests/unit/integrations/` | Offline tests: a mock transport serves the saved samples, filtered and paged the way DataSF does, and a fake Messages API drives the real Anthropic SDK. `test_live.py` holds the opt-in live checks |
| `tests/integration/test_pipeline.py` | A9: `run_week` with the real programs in their real order on the sample week, with fake DataSF, CSLB and Claude. Checks the leads, lists and files; that a rerun changes nothing; that lists are still built while Claude is down and summaries are added on the next run; and that a new database runs nothing until CSLB serves its file |
| `tests/fixtures/` | Real DataSF permits and contacts for the week of Sep 20–26, 2026, and 212 CSLB license rows (including Swinerton's license 92, which the week's contacts write as `000092`). Personal names and homeowner fields are removed |
| `feedback/` | Empty except for `__init__.py` |

## Conventions

These come from the design's organizing rules and ADR-014. Follow them in new code.

- **One program, one file, one `run()`.** `run_hourly.py` only decides what's due.
- **Weekly programs take `week`.** `run(week, *, engine=None, ...)` returns an `Outcome`. The
  scheduler works the week out from the time; anything that depends on the time of day takes a
  `now` or `today` argument so tests can fix it.
- **The scheduler records runs.** Programs never write to `runs` themselves: `ingestion` and others
  may not import `monitoring` (ADR-012), so `run_week` records each program's start, outcome or
  failure.
- **Repositories take a connection.** Every `repository.py` function's first argument is a
  `Connection`. A program opens one `transaction()` per unit of work and passes the connection
  down. No repository opens its own transaction.
- **Each table has one owner.** Only the owning feature's `repository.py` touches its table:
  `ingestion` owns permits, contacts and contractors; `leads` owns leads and label_examples;
  `lists` owns lists and list_items; `customers` owns customers; `feedback` owns replies;
  `monitoring` owns runs; `dashboard` owns sessions; `core/settings_store.py` owns settings.
- **Only `integrations/` calls outside services.** Clients return typed records whose fields match
  the table they feed (a test checks each one), take an optional `client` for tests, and raise a
  `...Unavailable` error for problems worth retrying later.
- **Live checks are opt-in.** Tests that call real services are marked `live` and run only with
  `RUN_LIVE=1`; everything else runs offline.
- **Imports point one way.** `lint-imports` enforces the table in ADR-012; for example, `lists`
  can't import `ingestion`. That's why leads keep their own copy of the contractor's name and phone.
- **Every schema change goes through a migration.** Edit `models.py`, then run
  `alembic revision --autogenerate -m "..." --rev-id NNNN`. Read and tidy the result; a test fails
  if models and migrations disagree.
- **Stack, data model, outside-service or rule changes need a new ADR first.** An accepted ADR is
  never edited; a new one replaces it, and only the old one's status line changes.
- **Tests mirror the code:** `tests/unit/<feature>/`.
- **No personal names in the database or in fixtures** (ADR-010, ADR-019).

## Decisions made during the build

| ADR | Decision | Where it bites |
| --- | --- | --- |
| [014](adr/0014-sqlalchemy-core-and-alembic.md) | SQLAlchemy Core, psycopg 3, Alembic, tests on real Postgres. **Still Proposed**, awaiting the founder | All database code |
| [015](adr/0015-project-value-is-revised-cost.md) | Value is `revised_cost`, falling back to `estimated_cost`; neither means Excluded, "no project value" | `match` |
| [016](adr/0016-owner-builder-permits-excluded.md) | License `OWNER` or `OWN` means Excluded, "owner-builder" | `match` |
| [017](adr/0017-only-issued-and-reinstated-permits.md) | Only `issued` and `reinstated` can be leads; anything else is Excluded, "status &lt;value&gt;" | `match` |
| [018](adr/0018-append-only-with-primary-address-version.md) | Append-only; a version already stored isn't added again; current permit = newest row with `primary_address_flag = 'Y'`. Replaces ADR-007 | `collect`, ingestion repository |
| [019](adr/0019-store-only-contractor-contacts.md) | Request and store only `role = 'contractor'` contacts and only the listed fields | `integrations/datasf.py`, `collect` |
| [020](adr/0020-active-license-is-clear-and-unexpired.md) | Active means `PrimaryStatus = 'CLEAR'` and not past `ExpirationDate`; a license not in the file means Hold | `match` |
| [021](adr/0021-contractor-type-general-or-specialty.md) | Classification codes normalized (`C-6` becomes `C6`); General if A, B or B2, otherwise Specialty | `collect`, `enrich` |
| [022](adr/0022-collect-refreshes-five-weeks.md) | `collect` pulls the batch week and the 4 weeks before it, with contacts, so Waiting permits and later status changes are seen | `collect` |
| [023](adr/0023-cslb-fallback-to-recent-snapshot.md) | If CSLB fails, keep a snapshot up to 14 days old and flag the run; older or none fails the run | `collect` |
| [024](adr/0024-waiting-and-hold-rechecked-leads-final.md) | `match` rechecks Waiting and Hold permits each week for 4 weeks after the issue week, then excludes them; Lead and Excluded are final; a late lead joins the week it became one | `match`, leads repository |
| [025](adr/0025-duplicate-leads-same-contractor-and-street-address.md) | Duplicates are a contractor's leads at the same street number, name and suffix (unit ignored) in the same week; the highest value keeps the lead | `enrich` |
| [026](adr/0026-merged-lead-value-is-the-sum.md) | A merged lead's value is the sum of its permits' values; the $25,000 threshold stays per permit | `enrich` |
| [027](adr/0027-enrich-runs-before-label.md) | The Sunday order is collect, match, enrich, label, build_lists, check: merge first, then label only the leads that remain | `run_week` |
| [028](adr/0028-claude-writes-every-summary.md) | Claude writes every summary; keyword rules decide the category where they match | `label` |
| [030](adr/0030-owner-only-google-sign-in.md) | Only `OWNER_EMAIL` can sign in, with Google (`openid email`, no names); sessions are server-side for 12 hours; replaces ADR-003's password. Multiple users wait for their own ADR | `dashboard/auth.py`, `integrations/google_signin.py` |

**`match` details (implementation, no ADR):**
- Checks run cheapest first: status, then value, then contractor (Waiting), owner-builder,
  license in CSLB (Hold), license active.
- When a permit lists several current contractors, the one with no end date wins, then the most
  recently added.
- License numbers are compared with leading zeros stripped; contacts sometimes pad them and CSLB
  never does.
- The value threshold is the `default_minimum_value` setting ($25,000); a customer's own minimum
  can only raise it.
- Hold permits are printed in the run output (notes) until the Review tab exists.

**`enrich` and `label` details (implementation, no ADR):**
- Activity is the number of permits naming the contractor, issued in the 52 weeks up to the
  batch week.
- The contractor's name is CSLB's official name, stored as CSLB writes it (capitals); the export
  will tidy the casing.
- Addresses drop DataSF's zero padding ("09th" becomes "9th") and treat a unit of "0" as none.
- The keyword rules were tuned on the reference set. On 50 unseen permits they were 89% right
  before three fixes, so their true accuracy is somewhat below the 100% the test now shows.

**Lists and export details (implementation, no ADR):**
- Only the batch week's Leads go into its lists. A list past Draft is never rebuilt.
- Contractor names are tidied from CSLB's capitals by a heuristic: two-letter words and LLC-style
  abbreviations stay in capitals. Some acronyms still come out wrong ("Wci-GC Inc").
- Each lead links to its city permit page:
  `https://dbiweb02.sfgov.org/dbipts/default.aspx?page=Permit&PermitNumber=<number>`.

**Claude model:** `claude-haiku-4-5`, the design's "small fast model", chosen by the founder on
2026-09-30. No ADR, since it follows the design. About $1 a month at ~100 permits a week.

**Schema choices beyond the design's key fields:**
- **Version keys:** a permit row version is `(record_id, data_as_of)`. A contact row version is
  `(contact_id, pts_agent_id, role, data_as_of)`, because DataSF's contact `id` alone repeats.
  Both were checked against the full datasets. Appends use these keys to skip rows already stored.
- **`leads` columns:**
  - `zipcode`, which the customer ZIP filter needs.
  - `merged_permit_numbers`, for duplicates merged by `enrich`.
  - `contractor_name` and `contractor_phone`, copied from `contractors` so a sent list never
    changes and `lists` never reads an `ingestion` table.
- **`customers.stripe_status`:** the raw Stripe status. "Card failed" means `past_due`.
- **`replies.gmail_message_id`** (unique) and **`from_address`:** so replies are read once, and
  unmatched ones can be shown.
- **`runs`:** a `week` column, a `flags` column (migration 0002), and statuses `Running`, `OK`,
  `Flagged` and `Failed`.

## Data sources at a glance

Full detail is in [data-sources.md](data-sources.md).

- **DataSF permits:** `https://data.sf.gov/resource/i98e-djp9.json`. Use the `data.sf.gov` host;
  the old `data.sfgov.org` host returns a 301 redirect. Query by
  `issued_date between '<Sun>T00:00:00' and '<Sat>T23:59:59'`; the dates are Pacific wall-clock
  time. About 300 permits a week, with one row per address.
- **DataSF contacts:** `https://data.sf.gov/resource/3pee-9qhc.json`. Query by
  `role = 'contractor' AND permit_number in (...)`, in chunks of 100. Loaded daily.
- **CSLB License Master:**
  `https://www.cslb.ca.gov/OnlineServices/DataPortal/DownLoadFile.ashx?fName=MasterLicenseData&type=C`.
  A plain GET returns a 78 MB CSV, UTF-8 with a byte-order mark (about 245,000 rows), refreshed
  daily. The classifications column is named `Classifications(s)`.
- **Last week under the final rules:** 298 permits gave 118 Lead, 10 Waiting, 2 Hold and 168
  Excluded.

## Next steps

Stage A, in order:

| # | Work | Rules it follows | Est. |
| --- | --- | --- | --- |
| A9 | The first live run on Supabase (the full-pipeline test is done) | – | 30 min |

The first live run, once `DATABASE_URL` (the Session pooler string) and `ANTHROPIC_API_KEY` are
in `.env`:

1. `alembic upgrade head` creates the tables.
2. `python scripts/backfill_history.py` loads 3 years of history, which the 52-week activity
   needs. Locally this took 4 minutes; over the network it may take longer, and it can be rerun.
3. `python scripts/load_customers.py <file>`, only with real customers. Without customers,
   `build_lists` makes no lists, but every other program still runs.
4. `python -m sitestart.scheduler.run_week`, after about 7:05 a.m. Pacific. A new database has no
   CSLB snapshot to fall back on, and CSLB served an empty file until about 7 a.m. on 2026-10-01.
5. Check that every row in `runs` is OK, then look at the files in `output/<week>/`.

Stage B and C items are listed in design.md under "Build order". Before Stage B, unmatched Tally
responses need somewhere to live: a new table or field, with an ADR.

## Open items

**Needed from the founder, in the order work needs them:**
1. **A response to PermitSF** (see Risks). Permit types are moving to a city system whose public
   data has no contractor or project value, and reroofing is already gone from our source.
   Options: ask DataSF or DBI whether contractor and valuation fields are planned for the
   PermitSF dataset; accept a narrower product built on what stays in DBI; or look into other
   sources. This doesn't block Stage A.
2. A Supabase project and its Session pooler connection string, for the first live run (A9).
3. Edits to the draft category list (`docs/categories.md`), which has four questions at the end.
4. An Anthropic API key, for live labelling and the live Claude check.
5. Optional: a free DataSF app token (`DATASF_APP_TOKEN`), to avoid throttling.
6. For the Sunday framework test: a Google OAuth client (Web application; consent screen
   External, in Testing with the owner as the only test user; redirect URI
   `http://localhost:<port>/auth/callback`) and the four sign-in settings in `.env`.
7. The first customers' filters (ZIP codes, categories, minimum value), for A7.
8. A decision on ADR-014, which is still Proposed.
9. The lawyer's written sign-off required by ADR-010, before the first sale.

**Known inconsistencies:**
- design.md line 48 still says the newest row per permit number is the current version
  (superseded by ADR-018). Line 52 still has the old lead rule (superseded by ADR-015, 016, 017
  and 020). The design is the manager's document and hasn't been edited.
- `docs/adr/adr.md` mirrors the manager's ADR document and stops at ADR-013. `adr/README.md` is the
  current index.

**Risks:**
- **Lead supply is moving to PermitSF.** Since February 2026 the city has moved permit types to a
  new OpenGov system whose dataset (`tyz3-vt28`) has no contractor, license, description or value.
  Reroofing moved in July 2026 (from about 300 permits a month in our source to 4), windows and
  siding in March, kitchen and bath remodels in September. Monthly permits in our source fell from
  about 2,000 to 1,363 in August 2026. Details and numbers: data-sources.md, "PermitSF".
- **CSLB served an empty file on the morning of 2026-10-01** until between 6:59 and 7:04 a.m.
  Pacific, apparently while rebuilding it; when the gap starts is unknown (see data-sources.md). If the gap regularly covers
  Sunday 5 a.m., move the CSLB download to another hour in Stage B; meanwhile ADR-023's fallback
  covers one missed week. The first `collect` on a new database needs CSLB to be up, since there
  is no snapshot to fall back on.
- The CSLB download link isn't documented; it was found through CSLB's download form. If it
  changes, `CSLBFormatChanged` or `CSLBUnavailable` says so. Fall back to downloading the file by
  hand.
- Stage A's estimate is at the top of its budget. The category list is the input most likely to
  hold it up.
- Daylight saving ends Sunday Nov 1, 2026, during Stage B. Test `run_hourly` across that date with
  a fixed `now` before deploying.
- Tally's API hasn't been checked for reading form submissions. Check before building `sync`;
  ADR-005 rules out webhooks.
- Leads cluster downtown, so customers with narrow ZIP filters will often get lists of fewer than
  5 leads and be flagged by `check`.
