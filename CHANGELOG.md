# Changelog

Notable changes to SiteStart. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Nothing has been released yet, so every change so far is under Unreleased.

## [Unreleased]

### Added

- **Owner-only Google sign-in for the dashboard (ADR-030),** ready for the dashboard to use.
  - Only `OWNER_EMAIL` can sign in. Google is asked for `openid email` only, so no names are
    received. Every other account sees "This account doesn't have access." and nothing about it
    is kept.
  - `integrations/google_signin.py` checks the ID token's signature, issuer, audience, expiry,
    nonce and verified email.
  - `dashboard/auth.py` keeps sessions on the server for 12 hours, in a new `sessions` table
    (migration `0004`), storing only a keyed hash of each session id. Signing out ends a
    session at once.
  - New settings `OWNER_EMAIL`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET` and
    `SESSION_SECRET` replace `DASHBOARD_PASSWORD`. New dependency: PyJWT.
- **The full-pipeline test (Stage A, first part of A9).** `tests/integration/test_pipeline.py`
  runs `run_week` on the saved sample week with the real programs, faking only DataSF, CSLB and
  Claude. It checks that:
  - each customer's list and files come out as expected;
  - running the week again changes nothing;
  - lists are still built while Claude is down, and the next run adds the summaries;
  - on a new database, nothing runs until CSLB serves its file.
- **`docs/dashboard-brief.md`:** what is built and left, and the facts, schema gaps and open
  questions for designing the dashboard.
- **Customers, lists and the export (Stage A, A7 and the rest of A8).**
  - `scripts/load_customers.py` loads customers from a CSV until Stripe sync exists; the made-up
    example is in `tests/fixtures/customers/`, and real files are kept out of git.
  - `lists/build_lists.py` makes one Draft list per Trial or Active customer: their filters, no
    lead sent to them before, the 25 most valuable.
  - `lists/export.py` writes each customer's Excel file, CSV and email table to `output/<week>/`,
    with links to the city's permit pages.
  - `python -m sitestart.scheduler.mark_sent` marks lists Sent after you email them by hand.
  - `run_week` now runs the whole sequence through `build_lists`.
  - Migration `0003` adds `leads.issued_date`, which `enrich` copies from the permit.
- **`enrich` and `label` (Stage A, rest of A6).**
  - ADR-027: the Sunday order is collect, match, enrich, label, so duplicates merge before
    anything is labelled.
  - ADR-028: Claude writes every lead's summary; keyword rules decide the category where they
    match.
  - `leads/enrich.py` adds the address, ZIP code, neighborhood, contractor name, phone and type,
    and 52-week activity, then merges duplicates (ADR-025, ADR-026). The week of Sep 20–26 goes
    from 121 leads to 112.
  - `leads/label_rules.py` and `leads/label.py`: keyword rules first, then Claude. Without an API
    key, rule categories are kept and the run is flagged until summaries can be written.
  - `docs/categories.md`: a draft list of 13 categories plus Other for the founder to edit.
  - `tests/fixtures/labels/reference_set.csv`: 198 permits labelled by hand. The rules must stay
    at least 95% right on the ones they label and label at least 60%.
- **`match` (Stage A, first part of A6).**
  - ADR-024: Waiting and Hold permits are rechecked each week for 4 weeks after their issue
    week, then excluded; Lead and Excluded are final; a late lead joins the week it became one.
  - ADR-025 and ADR-026, for `enrich`: a contractor's leads at the same street address in the
    same week merge into one lead, valued at the sum of its permits.
  - `leads/match.py` gives each permit a status and reason. Checks run cheapest first, the
    contractor still on the permit wins, and zero-padded license numbers match CSLB.
  - `leads/repository.py` saves evaluations and never changes a Lead or Excluded row.
  - `run_week` now runs `collect` then `match`, and prints Hold permits. On 2026-10-01's data,
    the week of Sep 20–26 gives 121 Leads, 4 Waiting, 0 Hold and 172 Excluded.
- **`collect`, the backfill and the single command (Stage A, steps A4, A5 and part of A8).**
  - ADR-022: each `collect` run pulls the batch week and the 4 weeks before it, with contractor
    contacts, so Waiting permits and later status changes are seen.
  - ADR-023: if CSLB fails, `collect` keeps a snapshot up to 14 days old and flags the run.
  - `ingestion/repository.py` appends permits and contacts (skipping versions already stored),
    bulk-replaces the CSLB table, and reads current versions for `match` and `enrich` (ADR-018).
  - `ingestion/collect.py`, the `collect` program.
  - `scripts/backfill_history.py` loads 3 years, a month at a time, and can be rerun. A local run
    loaded 71,444 permit rows and 66,994 contractor contacts in 4 minutes.
  - `python -m sitestart.scheduler.run_week` runs the Sunday sequence for one week (so far:
    `collect`) and records each run in `runs` (`monitoring/repository.py`).
  - `core/outcome.py`: what every program returns, row counts and flags.
  - Migration `0002` adds `runs.flags`.
  - `tests/fakes.py` shares saved samples and fake services across tests, and the
    `committing_engine` fixture serves code that commits its own transactions.
- **Outside-service clients (Stage A, step A3): DataSF, CSLB and Claude.**
  - `integrations/datasf.py` fetches a date range of issued permits and the contractor contacts
    for a set of permits (ADR-019), and checks that the columns we use still exist. It returns
    typed records that match the permits and contacts tables, pages large results, and retries
    throttling and outages.
  - `integrations/cslb.py` streams the License Master download to disk, rejecting error pages and
    truncated files, and reads it one license at a time with classifications normalized
    (ADR-021). A full parse of all 245,421 licenses takes about 3 seconds and peaks at 54 MB.
  - `integrations/claude.py` labels one permit with `claude-haiku-4-5`, the design's "small fast
    model": a category from the configured list or "Other" (enforced by a JSON schema and
    re-checked, per ADR-009) and a one-line summary. Your correction examples go in a cacheable
    system prompt. Refusals become "Other" and are flagged, and outages raise `ClaudeUnavailable`.
  - Offline tests against the saved samples and a fake Messages API, and opt-in live checks:
    `RUN_LIVE=1 pytest -m live`.
- **`docs/technical-handoff.md`:** current state, setup, conventions, decisions made during the
  build, next steps and open items, for whoever picks up the work. The README links to it.
- **Rules for `collect`, `match` and `enrich`**, settled from the data check (ADR-015 to ADR-021):
  - Project value is `revised_cost`.
  - Owner-builder permits are excluded.
  - Only `issued` and `reinstated` permits can become leads.
  - A permit's current version is its newest primary-address row.
  - Only contractor contacts are stored, with no personal names.
  - A license is active when it is `CLEAR` and not expired.
  - Contractor type is General (A, B or B-2) or Specialty.
- **Database foundations (Stage A).**
  - ADR-014, *Proposed*: SQLAlchemy Core for tables and queries, psycopg 3 as the driver, Alembic
    for migrations, and tests against real Postgres.
  - `core/config.py` reads every environment variable listed in `.env.example`, with a clear error
    naming any that are missing.
  - `core/database.py` provides connections and `transaction()`, and converts Supabase connection URLs
    for psycopg 3.
  - `core/clock.py` handles Pacific time and Sunday-to-Saturday weeks, including across daylight saving changes.
  - `core/models.py` defines the 11 tables.
  - `core/settings_store.py` reads and writes the settings table, with defaults.
  - Migration `0001` creates the 11 tables. Alembic is configured in `pyproject.toml`.
  - Tests for every `core/` module. Each test session gets a scratch Postgres database that is
    dropped afterwards. One test checks that the models match the migrations.
  - CI runs the tests against a Postgres 17 service.
- **Data check** of DataSF permits and contacts and the CSLB License Master, against live data for
  the week of Sep 20–26, 2026.
  - `docs/data-sources.md` records endpoints, column quirks, a dry run of the `match` rules
    (118 leads from 298 permits) and the questions it raised.
  - Real samples in `tests/fixtures/`, with personal names and homeowner fields removed.
- **Project skeleton:** feature folders from the Software design, ADRs 001–013, import rules
  (ADR-012) enforced by import-linter, a layout test, and CI running ruff, lint-imports and pytest.

### Changed

- ADR-003's password is superseded by ADR-030; the rest of ADR-003 stands.
- The draft category list and labelling instruction are the Settings defaults.
- `run_week` runs `collect`, `match`, `enrich` and `label`, and prints each merge.
- `Outcome` gains `notes`: lines shown in the run output but not stored, such as Hold permits.
- The CSLB test sample gains Swinerton Builders' license 92, which the sample week's contacts
  write as `000092`. `docs/data-sources.md` no longer calls `000092` a placeholder.
- An empty or cut-off CSLB download now counts as temporary (`CSLBUnavailable`) and is retried.
  On the morning of 2026-10-01 CSLB served an empty file until about 7 a.m. Pacific, apparently
  while rebuilding it.
- `docs/data-sources.md` records that the city is moving permit types (reroofing, windows and
  siding, kitchen and bath remodels) to PermitSF, whose public data has no contractor or project
  value, and the drop this causes in our source.
- SQLAlchemy 2.1 is now the minimum version (for `distinct_on`), and deprecated SQLAlchemy usage
  fails the tests.
- ADR-007 is superseded by ADR-018. Append-only storage is unchanged; the current version of a
  permit is now its newest primary-address row.
- `docs/data-sources.md` now lists the decisions and their ADRs instead of open questions, and its
  dry run uses the final rules: 118 leads, 10 Waiting, 2 Hold and 168 Excluded.
- The Software design document moved from `docs/adr/design.md` to `docs/design.md`.
- Runtime dependencies added: SQLAlchemy, psycopg, Alembic, python-dotenv, tzdata, httpx2, the Anthropic SDK and openpyxl.
- `.env.example` says to use Supabase's Session pooler connection string and adds `TEST_DATABASE_URL`.
- The README covers Postgres for tests, running migrations and changing the schema.
