# ADR-014: SQLAlchemy Core and Alembic for database access and migrations

Status: Proposed
Date: 2026-09-30

## Context
Every feature reads and writes the one Postgres database through its own `repository.py`. The design asks for the 11 table definitions in `core/models.py` and numbered schema changes in `migrations/`. Before any feature is built, we need one way to define tables, write queries, change the schema safely and test against the same kind of database that runs in production.

## Decision
- **Tables:** defined once as SQLAlchemy 2 Core `Table` objects in `core/models.py`. No ORM classes.
- **Queries:** repositories build queries with SQLAlchemy's expression language and return plain rows. Raw SQL strings only where the expression language can't say it.
- **Driver:** psycopg 3.
- **Transactions:** repository functions take a `Connection` argument. A program opens one transaction per unit of work with `core.database.transaction()` and passes the connection down.
- **Migrations:** Alembic, in `migrations/`, with revision IDs numbered `0001`, `0002`, and so on. Autogenerate may draft a migration, but every migration is read and edited by hand before it is committed.
- **Tests:** run against real Postgres. Locally that's any Postgres server named in `TEST_DATABASE_URL`; CI uses a Postgres 17 service. A test checks that `core/models.py` and the migrations describe the same schema.

## Consequences
Each table has one definition, and the queries built from it are checked by Python instead of being strings. The schema's history lives in the repository, and a schema change is a reviewed file. Tests need a running Postgres. Alembic adds one bookkeeping table, `alembic_version`, which is not one of the 11 product tables. There are two libraries to learn, but both are widely used and well documented.

## Rejected alternatives
- **SQLAlchemy ORM:** its sessions and identity map add hidden state, which a batch pipeline doesn't need.
- **Raw SQL with psycopg and a hand-written migration runner:** tables would be described in several places, and the runner would be ours to maintain.
- **SQLite for tests:** arrays, JSONB and conflict handling behave differently from Postgres, so tests could pass while production fails.
- **Supabase CLI migrations:** they tie schema changes to one vendor's tooling and give no Python table definitions.
