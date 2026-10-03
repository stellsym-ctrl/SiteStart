"""The table definitions and the migrations must describe the same schema (ADR-014)."""

import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

from sitestart.core.models import metadata

TABLES = {
    "permits",
    "contacts",
    "contractors",
    "leads",
    "customers",
    "lists",
    "list_items",
    "replies",
    "runs",
    "label_examples",
    "settings",
    "sessions",
}


def test_there_are_twelve_tables():
    assert set(metadata.tables) == TABLES


def test_migrations_match_models(conn):
    context = MigrationContext.configure(conn, opts={"compare_type": True})
    assert compare_metadata(context, metadata) == []


def test_migrations_downgrade_and_upgrade_cleanly(conn, alembic_cfg):
    command.downgrade(alembic_cfg, "base")
    assert set(sa.inspect(conn).get_table_names()) == {"alembic_version"}
    command.upgrade(alembic_cfg, "head")
    assert set(sa.inspect(conn).get_table_names()) == TABLES | {"alembic_version"}
