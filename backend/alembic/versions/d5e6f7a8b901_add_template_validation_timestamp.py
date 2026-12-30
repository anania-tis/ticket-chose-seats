"""add template validation timestamp

Revision ID: d5e6f7a8b901
Revises: c4e5f6a7b890
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "d5e6f7a8b901"
down_revision: Union[str, Sequence[str], None] = "c4e5f6a7b890"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "venue_template_versions",
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    connection = op.get_bind()
    validation_timestamp_count = connection.scalar(
        sa.text(
            "SELECT count(*) FROM venue_template_versions "
            "WHERE validated_at IS NOT NULL"
        )
    )
    if validation_timestamp_count:
        raise RuntimeError(
            "Cannot downgrade while validation timestamps exist; "
            "export or migrate this data before retrying."
        )

    op.drop_column("venue_template_versions", "validated_at")
