# Changelog

Notable changes to SiteStart. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Nothing has been released yet, so every change so far is under Unreleased.

## [Unreleased]

### Added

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

- ADR-007 is superseded by ADR-018. Append-only storage is unchanged; the current version of a
  permit is now its newest primary-address row.
- `docs/data-sources.md` now lists the decisions and their ADRs instead of open questions, and its
  dry run uses the final rules: 118 leads, 10 Waiting, 2 Hold and 168 Excluded.
- The Software design document moved from `docs/adr/design.md` to `docs/design.md`.
- Runtime dependencies added: SQLAlchemy, psycopg, Alembic, python-dotenv, tzdata, httpx2 and the Anthropic SDK.
- `.env.example` says to use Supabase's Session pooler connection string and adds `TEST_DATABASE_URL`.
- The README covers Postgres for tests, running migrations and changing the schema.
