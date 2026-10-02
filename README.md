# SiteStart

Weekly contractor leads from San Francisco building permits. Each Sunday the pipeline collects
newly issued permits from DataSF, matches them to licensed contractors in the CSLB list, labels
and enriches them, and builds a draft list for each customer. Lists are reviewed and approved on
the dashboard, then emailed on Monday.

One Python app, one Postgres database (Supabase), one Streamlit dashboard and one hourly job.
Why each choice was made: [`docs/adr/`](docs/adr/README.md). Picking up the work? Start with
[`docs/technical-handoff.md`](docs/technical-handoff.md).

## Setup

Requires Python 3.12, and Postgres for the database tests (for example `brew install postgresql@17`).

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env   # then fill in values
alembic upgrade head   # create or update the tables in DATABASE_URL
```

## Checks

```sh
pytest          # tests
ruff check .    # lint
ruff format .   # format
lint-imports    # import rules from ADR-012
```

Database tests create a scratch database on the server in `TEST_DATABASE_URL` (default: the local
server) and drop it afterwards. Without a server they are skipped locally; CI always runs them.

Tests that call the real DataSF and CSLB services are marked `live` and skipped by default. Run
them with `RUN_LIVE=1 pytest -m live` (about 2 minutes, mostly the 78 MB CSLB download).

## Changing the schema

Edit `src/sitestart/core/models.py`, then draft a migration and read it before committing:

```sh
alembic revision --autogenerate -m "Describe the change" --rev-id 0003   # the next free number
```

A test fails if the models and migrations disagree. Never change the database by hand (ADR-014).

## Running

Run the Sunday sequence for one week against `DATABASE_URL`: `collect`, `match`, `enrich`,
`label`, `build_lists`. Each customer's Excel, CSV and email-table files go to `output/<week>/`.

```sh
python -m sitestart.scheduler.run_week                                 # the week just ended
python -m sitestart.scheduler.run_week --week 2026-09-20 --through collect
```

Each program's run is recorded in the `runs` table. Before the first run on a new database, load
3 years of history (about 4 minutes; safe to stop and run again):

```sh
python scripts/backfill_history.py
```

Load customers from a CSV (format: `src/sitestart/customers/csv_import.py`; made-up example:
`tests/fixtures/customers/example_customers.csv`). Keep the real file outside the repository;
`customers*.csv` at the top level is ignored by git.

```sh
python scripts/load_customers.py path/to/customers.csv
```

After emailing a week's files by hand, mark the lists sent so those leads never repeat:

```sh
python -m sitestart.scheduler.mark_sent --week 2026-09-20 [--customer orders@example.com]
```

For local work, a Postgres database works in place of Supabase:

```sh
createdb sitestart_dev
DATABASE_URL=postgresql:///sitestart_dev alembic upgrade head
```

## Deploying

Not built yet. Stage B deploys to Render: one web service for the dashboard and one hourly cron
job running `scheduler/run_hourly.py`.

## Layout

```
src/sitestart/
├── core/           config, database, table definitions, settings, Pacific-time clock
├── integrations/   the only code that calls outside services
├── ingestion/      steps 1–3: collect
├── leads/          steps 4–8: match, label, enrich
├── lists/          steps 9–11: build_lists, check, send
├── feedback/       step 12: read replies
├── customers/      Stripe and Tally sync
├── monitoring/     run log and alerts
├── scheduler/      run_hourly.py, the only scheduled job
└── dashboard/      Streamlit app
```

## Rules

1. One program, one file, one `run()` function. `run_hourly.py` only decides what's due.
2. Only `integrations/` calls outside services.
3. Each table has one owner. Only that feature's `repository.py` reads and writes it.
4. Imports point one way (enforced by `lint-imports`):

   | Folder | May use |
   | --- | --- |
   | `dashboard`, `scheduler` | Any feature |
   | `monitoring` | `ingestion`, `leads`, `lists`, `customers` (read only) |
   | `feedback` | `lists`, `customers` |
   | `lists` | `leads`, `customers` |
   | `leads` | `ingestion` |
   | `ingestion`, `customers` | No other feature |
   | Every folder | `core`, `integrations` |

5. No keys in code. Secrets come from environment variables; `.env.example` lists them.
6. Schema changes only through `migrations/`. Never edit the database by hand.
7. Tests mirror the code: every feature folder has a matching folder under `tests/unit/`.
8. Record every significant decision in `docs/adr/` before the code changes.
