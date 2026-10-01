"""Reads and writes the settings table, which you edit on the dashboard's Settings page.

Values are stored as JSON. A setting that has never been saved reads as its default.
"""

from typing import Any

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.engine import Connection

from sitestart.core.models import settings

CATEGORIES = "categories"
AI_INSTRUCTION = "ai_instruction"
DEFAULT_MINIMUM_VALUE = "default_minimum_value"
EMAIL_TEMPLATE = "email_template"
ALERT_EMAIL = "alert_email"

DEFAULTS: dict[str, Any] = {
    CATEGORIES: [],
    AI_INSTRUCTION: None,
    DEFAULT_MINIMUM_VALUE: 25000,
    EMAIL_TEMPLATE: None,
    ALERT_EMAIL: None,
}


def _check_name(name: str) -> None:
    if name not in DEFAULTS:
        raise KeyError(f"Unknown setting {name!r}; known settings: {', '.join(DEFAULTS)}")


def get(conn: Connection, name: str) -> Any:
    _check_name(name)
    row = conn.execute(sa.select(settings.c.value).where(settings.c.name == name)).first()
    return DEFAULTS[name] if row is None else row.value


def get_all(conn: Connection) -> dict[str, Any]:
    saved = dict(conn.execute(sa.select(settings.c.name, settings.c.value)).all())
    return {name: saved.get(name, default) for name, default in DEFAULTS.items()}


def save(conn: Connection, name: str, value: Any) -> None:
    _check_name(name)
    statement = insert(settings).values(name=name, value=value)
    conn.execute(
        statement.on_conflict_do_update(
            index_elements=[settings.c.name],
            set_={"value": statement.excluded.value, "updated_at": sa.func.now()},
        )
    )
