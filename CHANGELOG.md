# Changelog

Notable changes to SiteStart. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).
Nothing has been released yet, so every change so far is under Unreleased.

## [Unreleased]

### Added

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
    (118 leads from 298 permits) and 7 open design questions.
  - Real samples in `tests/fixtures/`, with personal names and homeowner fields removed.
- **Project skeleton:** feature folders from the Software design, ADRs 001–013, import rules
  (ADR-012) enforced by import-linter, a layout test, and CI running ruff, lint-imports and pytest.

### Changed

- The Software design document moved from `docs/adr/design.md` to `docs/design.md`.
- Runtime dependencies added: SQLAlchemy, psycopg, Alembic, python-dotenv and tzdata.
- `.env.example` says to use Supabase's Session pooler connection string and adds `TEST_DATABASE_URL`.
- The README covers Postgres for tests, running migrations and changing the schema.
