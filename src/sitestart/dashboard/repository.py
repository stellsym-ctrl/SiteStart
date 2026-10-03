"""The sessions table (ADR-030): one row per dashboard sign-in, keyed by a hash of its id."""

from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from sitestart.core.models import sessions


def create_session(
    conn: Connection, id_hash: str, created_at: datetime, expires_at: datetime
) -> None:
    conn.execute(
        sa.insert(sessions).values(id_hash=id_hash, created_at=created_at, expires_at=expires_at)
    )


def is_live(conn: Connection, id_hash: str, now: datetime) -> bool:
    """True if the session exists, hasn't expired and hasn't been signed out."""
    statement = sa.select(sa.literal(True)).where(
        sessions.c.id_hash == id_hash,
        sessions.c.expires_at > now,
        sessions.c.revoked_at.is_(None),
    )
    return conn.execute(statement).first() is not None


def revoke_session(conn: Connection, id_hash: str, now: datetime) -> bool:
    """Ends the session at once. False if there was no live session to end."""
    statement = (
        sa.update(sessions)
        .where(sessions.c.id_hash == id_hash, sessions.c.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    return conn.execute(statement).rowcount > 0
