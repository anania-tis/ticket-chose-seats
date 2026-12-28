"""harden outbox events

Revision ID: b3d4e5f6a798
Revises: a1b2c3d4e5f6
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b3d4e5f6a798"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "outbox_events",
        sa.Column("idempotency_key", sa.String(length=36), nullable=True),
    )

    op.execute(
        """
        UPDATE outbox_events
        SET idempotency_key = md5(id::text || '-' || created_at::text)
        WHERE idempotency_key IS NULL
        """
    )

    op.alter_column(
        "outbox_events",
        "idempotency_key",
        existing_type=sa.String(length=36),
        nullable=False,
    )
    op.create_index(
        "ix_outbox_events_idempotency_key",
        "outbox_events",
        ["idempotency_key"],
        unique=True,
    )

    op.add_column(
        "outbox_events",
        sa.Column("failed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_outbox_events_failed_at",
        "outbox_events",
        ["failed_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_outbox_events_failed_at", table_name="outbox_events")
    op.drop_column("outbox_events", "failed_at")
    op.drop_index(
        "ix_outbox_events_idempotency_key",
        table_name="outbox_events",
    )
    op.drop_column("outbox_events", "idempotency_key")
