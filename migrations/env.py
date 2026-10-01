"""Alembic environment: migrates the database named by DATABASE_URL (ADR-014).

Tests pass their own connection in config.attributes["connection"] instead.
"""

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection

from sitestart.core.config import get_config
from sitestart.core.database import make_engine
from sitestart.core.models import metadata


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    """`alembic upgrade head --sql` prints the SQL instead of running it."""
    context.configure(dialect_name="postgresql", target_metadata=metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    connection = context.config.attributes.get("connection")
    if connection is not None:
        run_migrations(connection)
        return
    engine = make_engine(get_config().require("database_url"), poolclass=pool.NullPool)
    with engine.connect() as connection:
        run_migrations(connection)


if context.is_offline_mode():
    run_offline()
else:
    run_online()
