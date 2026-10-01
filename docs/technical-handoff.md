# Technical handoff

Last updated: 2026-09-30, after the DataSF, CSLB and Claude clients (A3).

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
| A. MVP: pipeline run by one command, lists sent by hand | Fri Oct 23 | **In progress.** Foundations and all three outside-service clients done; about 11.5 of the planned 14–18 hours remain |
| B. Automated core: scheduling, checks, sending, Stripe/Tally sync, main dashboard tabs | Sun Nov 15 | Not started |
| C. Full dashboard: replies, Leads and Replies tabs | Fri Dec 18 | Not started |

**Done:**
- The project skeleton, with feature folders and import rules enforced by import-linter.
- A data check against live DataSF and CSLB data, with real samples saved as test fixtures.
- `core/`: config, database, clock, the 11 table definitions and the settings store.
- Migration `0001`.
- Tests on real Postgres, and CI.
- ADR-014 to ADR-021.
- `integrations/`: the DataSF, CSLB and Claude clients, tested offline. DataSF and CSLB are
  also checked against the live services; the live Claude check needs an API key.

**Not started:** every program.

## Read these first

1. [design.md](design.md): the Software design, covering programs, dashboard, data model and build
   order. It is the spec, but two of its lines are out of date (see Open items).
2. [adr/README.md](adr/README.md): the 21 architecture decisions. ADR-014 onward were made during the
   build and refine the design.
3. [data-sources.md](data-sources.md): what DataSF and CSLB actually return, their quirks, and a
   dry run of last week's permits through the `match` rules.
4. [CHANGELOG.md](../CHANGELOG.md): what changed and when.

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
| Tests (109, about a second; live tests skipped) | `pytest` |
| Live checks against DataSF, CSLB and Claude (about 2 minutes; Claude needs `ANTHROPIC_API_KEY`) | `RUN_LIVE=1 pytest -m live` |
| Lint and format | `ruff check .` and `ruff format .` |
| Import rules (ADR-012) | `lint-imports` |
| Print the schema SQL without a database | `alembic upgrade head --sql` |
| Apply migrations to `DATABASE_URL` | `alembic upgrade head` |

Database tests create a scratch database on the server named in `TEST_DATABASE_URL` (default: the
local server), migrate it and drop it afterwards. Each test runs in a transaction that is rolled
back. Without a reachable server, the database tests skip locally but fail in CI.

## Repository and access

| What | Where | Notes |
| --- | --- | --- |
| Code | GitHub `stellsym-ctrl/SiteStart` (private), branch `main` | Pushes use HTTPS through the `gh` CLI login. The local SSH key isn't registered with this account |
| CI | GitHub Actions, `.github/workflows/ci.yml` | Runs ruff, lint-imports and pytest against a Postgres 17 service on every push and pull request |
| Database | Supabase | **Not created yet.** Use the Session pooler connection string as `DATABASE_URL` |
| Local Postgres | Homebrew `postgresql@14` on the founder's Mac | Supabase runs 15 or later and CI runs 17; nothing used so far differs between them |
| Secrets | `.env` locally, Render's Environment tab in production | `.env.example` lists every variable, and a test keeps it in step with `core/config.py` |

## What's built

| Path | What it does |
| --- | --- |
| `src/sitestart/core/config.py` | Reads environment variables into a `Config`. `require(name)` raises an error that names the missing variable |
| `src/sitestart/core/database.py` | `make_engine` and `get_engine` connect to Postgres with psycopg 3 and prepared statements off, which Supabase's pooler needs. `transaction()` commits, or rolls back if an error is raised |
| `src/sitestart/core/clock.py` | Pacific time: `now()`, `to_pacific()` and `at(day, hour)`. `Week` is a Sunday-to-Saturday week; `Week.just_ended(now)` is the week a Sunday run collects |
| `src/sitestart/core/models.py` | The 11 tables as SQLAlchemy Core `Table`s, plus the allowed status values (`LEAD_STATUSES`, `LIST_STATUSES` and so on) |
| `src/sitestart/core/settings_store.py` | `get`, `get_all` and `save` for the settings table, which holds JSON values. Unknown setting names raise an error |
| `migrations/` | Alembic, configured in `pyproject.toml` (there is no `alembic.ini`). `0001` creates the 11 tables |
| `src/sitestart/integrations/datasf.py` | `fetch_permits_issued(first_day, last_day)`, `fetch_contractor_contacts(permit_numbers)` and `missing_columns(dataset)`. Returns `PermitRow` and `ContactRow` records whose fields match the permits and contacts tables. Pages 50,000 rows at a time; retries throttling and outages, then raises `DataSFUnavailable` |
| `src/sitestart/integrations/cslb.py` | `download_license_master(dest)` streams the 78 MB file to disk and rejects error pages and truncated downloads; `read_licenses(path)` yields `LicenseRow` records one at a time, with classifications normalized. Errors: `CSLBUnavailable` (retry later), `CSLBFormatChanged` (needs a code change) |
| `src/sitestart/integrations/claude.py` | `label_permit(description, categories, instruction, examples)` returns a `Label`: a category from the list or "Other", a one-line summary, a `refused` flag and token counts. Uses `claude-haiku-4-5` with a JSON schema whose category enum is the configured list plus Other, and re-checks the answer (ADR-009). The instruction, categories and examples form a cached system prompt (Haiku only caches from 4,096 tokens). Errors: `ClaudeUnavailable` (connection, 429, 5xx, 529 after the SDK's 4 retries), `ClaudeError` (anything else) |
| `tests/conftest.py` | The `engine` fixture (per session), `conn` (rolled back after each test) and `alembic_cfg`. Skips tests marked `live` unless `RUN_LIVE=1` |
| `tests/unit/core/` | Tests for every `core` module, including one that the models match the migrations and one that downgrading and upgrading works |
| `tests/unit/integrations/` | Offline tests: a mock transport serves the saved samples, filtered and paged the way DataSF does, and a fake Messages API drives the real Anthropic SDK. `test_live.py` holds the opt-in live checks |
| `tests/fixtures/` | Real DataSF permits and contacts for the week of Sep 20–26, 2026, and 211 CSLB license rows. Personal names and homeowner fields are removed |
| Every other feature folder | Empty except for `__init__.py` |

## Conventions

These come from the design's organizing rules and ADR-014. Follow them in new code.

- **One program, one file, one `run()`.** `run_hourly.py` only decides what's due.
- **Programs take `now`.** Anything that depends on the time takes a `now: datetime` argument,
  so tests can fix the time and daylight saving changes can be tested.
- **Repositories take a connection.** Every `repository.py` function's first argument is a
  `Connection`. A program opens one `transaction()` per unit of work and passes the connection
  down. No repository opens its own transaction.
- **Each table has one owner.** Only the owning feature's `repository.py` touches its table:
  `ingestion` owns permits, contacts and contractors; `leads` owns leads and label_examples;
  `lists` owns lists and list_items; `customers` owns customers; `feedback` owns replies;
  `monitoring` owns runs; `core/settings_store.py` owns settings.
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
- **`runs`:** a `week` column, and statuses `Running`, `OK`, `Flagged` and `Failed`.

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
| A4 | `ingestion/repository.py`: append with conflict-skip on the version keys, replace `contractors` in one transaction, look up current versions. `ingestion/collect.py` | 018, 019 | 2 h |
| A5 | `scripts/backfill_history.py`: 3 years, about 72,000 permit rows plus contractor contacts | 018, 019 | 1 h |
| A6 | `leads/`: `match` (with Waiting re-checked for 4 weeks and Hold), `label_rules` and `label`, `enrich` (12-month activity, contractor type, name and phone copy, merging duplicates), and the repository | 009, 015–017, 020, 021 | 4 h |
| A7 | `lists/`: `build_lists`, `export` (Excel, CSV, email table), the repository. `customers/repository.py` and a CSV customer loader. A way to mark lists sent after sending by hand, so the "already sent" filter works | – | 2.5 h |
| A8 | `monitoring/repository.py` (the runs log) and the single command that runs `collect` through `build_lists` for a week. Put it in `scheduler/` so `run_hourly` reuses it in Stage B | 004 | 1 h |
| A9 | `tests/integration/`: the full pipeline on the fixtures, then a first live run on Supabase | – | 1 h |

Stage B and C items are listed in design.md under "Build order". Before Stage B, unmatched Tally
responses need somewhere to live: a new table or field, with an ADR.

## Open items

**Needed from the founder, in the order work needs them:**
1. A Supabase project and its Session pooler connection string, before A9.
2. The category list and about 10 example labels, before `label` in A6.
3. An Anthropic API key, for live labelling and the live Claude check.
4. Optional: a free DataSF app token (`DATASF_APP_TOKEN`), to avoid throttling.
5. The first customers' filters (ZIP codes, categories, minimum value), for A7.
6. A decision on ADR-014, which is still Proposed.
7. The lawyer's written sign-off required by ADR-010, before the first sale.

**Known inconsistencies:**
- design.md line 48 still says the newest row per permit number is the current version
  (superseded by ADR-018). Line 52 still has the old lead rule (superseded by ADR-015, 016, 017
  and 020). The design is the manager's document and hasn't been edited.
- `docs/adr/adr.md` mirrors the manager's ADR document and stops at ADR-013. `adr/README.md` is the
  current index.

**Risks:**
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
