"""add event template key

Revision ID: 3c4d8a1e9f20
Revises: 12ec97eabc8f
Create Date: 2026-12-22

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "3c4d8a1e9f20"
down_revision: Union[str, Sequence[str], None] = "f23e876df413"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "events",
        sa.Column(
            "template_key",
            sa.String(length=80),
            nullable=False,
            server_default="classic-seating",
        ),
    )
    op.execute(
        sa.text(
            "UPDATE events SET template_key = 'basketball-arena' "
            "WHERE lower(name) = 'kassa event'"
        )
    )


def downgrade() -> None:
    op.drop_column("events", "template_key")
