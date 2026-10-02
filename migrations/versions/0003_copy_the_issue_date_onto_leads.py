"""Copy the issue date onto leads

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-02 07:34:01.754237
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("leads", sa.Column("issued_date", sa.Date(), nullable=True))


def downgrade() -> None:
    op.drop_column("leads", "issued_date")
