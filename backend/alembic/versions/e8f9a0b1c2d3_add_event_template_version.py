"""associate events with immutable venue-template versions

Revision ID: e8f9a0b1c2d3
Revises: d5e6f7a8b901
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "e8f9a0b1c2d3"
down_revision: Union[str, Sequence[str], None] = "d5e6f7a8b901"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(
            sa.Column("template_version_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_events_template_version_id",
            "venue_template_versions",
            ["template_version_id"],
            ["id"],
            ondelete="RESTRICT",
        )
    op.create_index(
        "ix_events_template_version_id",
        "events",
        ["template_version_id"],
        unique=False,
    )


def downgrade() -> None:
    connection = op.get_bind()
    associated_event_count = connection.scalar(
        sa.text(
            "SELECT count(*) FROM events "
            "WHERE template_version_id IS NOT NULL"
        )
    )
    if associated_event_count:
        raise RuntimeError(
            "Cannot downgrade while events reference template versions; "
            "migrate or clear these associations before retrying."
        )

    op.drop_index("ix_events_template_version_id", table_name="events")
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint(
            "fk_events_template_version_id",
            type_="foreignkey",
        )
        batch_op.drop_column("template_version_id")
