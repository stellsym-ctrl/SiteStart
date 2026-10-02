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

# A draft for the founder to edit: docs/categories.md explains each category. The keyword rules
# in leads/label_rules.py and the instruction below use these names.
DRAFT_CATEGORIES = [
    "Kitchen or bath remodel",
    "Interior remodel",
    "Tenant improvement",
    "Addition",
    "New construction",
    "ADU or unit legalization",
    "Seismic or foundation",
    "Roofing",
    "Windows, doors or siding",
    "Facade, decks and repairs",
    "Fire protection",
    "Mechanical, electrical or plumbing",
    "Solar or EV charging",
]

DRAFT_AI_INSTRUCTION = (
    "Each message is the work description from one San Francisco building permit. Choose the one "
    "category that best describes the main work, and write a plain-English summary of the work "
    "in one sentence of at most 20 words, spelling out abbreviations such as (e) existing, (n) "
    "new, 2/f second floor and ti tenant improvement.\n\n"
    "Kitchen or bath remodel is work limited to kitchens and bathrooms. If the job also changes "
    "other rooms (bedrooms, living or family rooms, layout, stairs), it is an Interior remodel. "
    "Tenant improvement is interior work in offices, shops, restaurants and other commercial "
    "space. Addition adds floor area outside the existing building. A new or legalized dwelling "
    "unit is ADU or unit legalization, even if built new. Work that is mainly a foundation or "
    "seismic strengthening is Seismic or foundation, even if it also adds a room. Use Other "
    "for wireless antennas, demolition, permit renewals and anything that fits no category."
)

DEFAULTS: dict[str, Any] = {
    CATEGORIES: DRAFT_CATEGORIES,
    AI_INSTRUCTION: DRAFT_AI_INSTRUCTION,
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
