"""An audit entry that Core refused for good keeps that mark, so the operator can see and count it.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-24
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("outbox", sa.Column("refused", sa.String(length=20), nullable=True), schema="tavan_api")
    op.create_index(
        "ix_outbox_refused", "outbox", ["refused"], postgresql_where="refused IS NOT NULL", schema="tavan_api"
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_refused", table_name="outbox", schema="tavan_api")
    op.drop_column("outbox", "refused", schema="tavan_api")
