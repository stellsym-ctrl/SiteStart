"""Connection and transactions (ADR-014).

Repository functions take a Connection. A program opens one transaction per unit of work and
passes the connection down:

    with transaction() as conn:
        repository.save_permits(conn, rows)
"""

from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from sitestart.core.config import get_config


def normalize_url(url: str) -> str:
    """Supabase gives postgresql:// or postgres:// URLs; SQLAlchemy needs psycopg 3 named."""
    for prefix in ("postgresql://", "postgres://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url.removeprefix(prefix)
    return url


def make_engine(url: str, **kwargs: Any) -> Engine:
    return sa.create_engine(
        normalize_url(url),
        pool_pre_ping=True,
        # Supabase's transaction pooler doesn't support prepared statements.
        connect_args={"prepare_threshold": None},
        **kwargs,
    )


@cache
def get_engine() -> Engine:
    return make_engine(get_config().require("database_url"))


@contextmanager
def transaction(engine: Engine | None = None) -> Iterator[Connection]:
    """Commits when the block finishes; rolls back everything if it raises."""
    with (engine or get_engine()).begin() as conn:
        yield conn
