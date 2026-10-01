"""Shared test fixtures.

Database tests run against real Postgres (ADR-014). TEST_DATABASE_URL names a server where the
tests may create and drop a scratch database; it defaults to the local server. Without a server,
database tests are skipped locally but fail in CI.
"""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.config import Config as AlembicConfig
from sqlalchemy.engine import Connection, Engine, make_url

from sitestart.core.database import make_engine, normalize_url
from sitestart.core.models import metadata

# Tests must never reach the real database. An empty value also stops .env from supplying one.
os.environ["DATABASE_URL"] = ""

ROOT = Path(__file__).resolve().parents[1]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """Tests marked `live` call real outside services, so they only run when RUN_LIVE=1."""
    if os.environ.get("RUN_LIVE") == "1":
        return
    skip = pytest.mark.skip(reason="calls a real outside service; set RUN_LIVE=1 to run")
    for item in items:
        if "live" in item.keywords:
            item.add_marker(skip)


def alembic_config(connection: Connection) -> AlembicConfig:
    """Alembic, set to run migrations on `connection` instead of DATABASE_URL."""
    config = AlembicConfig(toml_file=str(ROOT / "pyproject.toml"))
    config.attributes["connection"] = connection
    return config


@pytest.fixture(scope="session")
def engine() -> Iterator[Engine]:
    """A fresh database, migrated to the latest schema, for the whole test session."""
    server_url = os.environ.get("TEST_DATABASE_URL") or "postgresql:///postgres"
    admin = make_engine(server_url, isolation_level="AUTOCOMMIT", poolclass=sa.pool.NullPool)
    name = f"sitestart_test_{os.getpid()}"
    try:
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE IF EXISTS "{name}"'))
            conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    except sa.exc.OperationalError as error:
        if os.environ.get("CI"):
            raise
        pytest.skip(f"No Postgres at TEST_DATABASE_URL ({error.orig}); database tests skipped")

    url = make_url(normalize_url(server_url)).set(database=name)
    test_engine = make_engine(url.render_as_string(hide_password=False))
    with test_engine.begin() as conn:
        command.upgrade(alembic_config(conn), "head")
    yield test_engine

    test_engine.dispose()
    with admin.connect() as conn:
        conn.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))


@pytest.fixture
def conn(engine: Engine) -> Iterator[Connection]:
    """A connection whose changes are rolled back after the test."""
    with engine.connect() as connection:
        transaction = connection.begin()
        yield connection
        transaction.rollback()


@pytest.fixture
def committing_engine(engine: Engine) -> Iterator[Engine]:
    """For code that opens and commits its own transactions, such as programs.

    Every table is emptied afterwards, so the next test starts clean.
    """
    yield engine
    tables = ", ".join(metadata.tables)
    with engine.begin() as conn:
        conn.execute(sa.text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


@pytest.fixture
def alembic_cfg(conn: Connection) -> AlembicConfig:
    """Alembic bound to the test's connection, so its migrations are rolled back too."""
    return alembic_config(conn)
