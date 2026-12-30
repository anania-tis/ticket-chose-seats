"""add logical venue templates and immutable versions

Revision ID: c4e5f6a7b890
Revises: b3d4e5f6a798
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "c4e5f6a7b890"
down_revision: Union[str, Sequence[str], None] = "b3d4e5f6a798"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "venue_templates",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("key", sa.String(length=80), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("key", name="uq_venue_templates_key"),
    )
    op.create_table(
        "venue_template_versions",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_id", sa.Integer(), nullable=False),
        sa.Column("version_number", sa.Integer(), nullable=False),
        sa.Column("schema_version", sa.String(length=20), nullable=False),
        sa.Column("document", sa.JSON(), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default=sa.text("'DRAFT'"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_admin_id", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "version_number > 0",
            name="ck_venue_template_version_positive",
        ),
        sa.CheckConstraint(
            "length(trim(schema_version)) > 0",
            name="ck_venue_template_schema_version_non_empty",
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'VALIDATED', 'PUBLISHED', 'RETIRED')",
            name="ck_venue_template_version_status",
        ),
        sa.CheckConstraint(
            "(status IN ('PUBLISHED', 'RETIRED') AND published_at IS NOT NULL) "
            "OR (status IN ('DRAFT', 'VALIDATED') AND published_at IS NULL)",
            name="ck_venue_template_version_publication_timestamp",
        ),
        sa.ForeignKeyConstraint(
            ["template_id"],
            ["venue_templates.id"],
            name="fk_venue_template_versions_template_id",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_admin_id"],
            ["admins.id"],
            name="fk_venue_template_versions_created_by_admin_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_id",
            "version_number",
            name="uq_venue_template_versions_number",
        ),
    )
    op.create_index(
        "ix_venue_template_versions_template_id",
        "venue_template_versions",
        ["template_id"],
        unique=False,
    )
    op.create_index(
        "ix_venue_template_versions_created_by_admin_id",
        "venue_template_versions",
        ["created_by_admin_id"],
        unique=False,
    )


def downgrade() -> None:
    connection = op.get_bind()
    version_count = connection.scalar(
        sa.text("SELECT count(*) FROM venue_template_versions")
    )
    template_count = connection.scalar(
        sa.text("SELECT count(*) FROM venue_templates")
    )
    if version_count or template_count:
        raise RuntimeError(
            "Cannot downgrade while venue-template identities or versions exist; "
            "export or migrate this data before retrying."
        )

    op.drop_index(
        "ix_venue_template_versions_created_by_admin_id",
        table_name="venue_template_versions",
    )
    op.drop_index(
        "ix_venue_template_versions_template_id",
        table_name="venue_template_versions",
    )
    op.drop_table("venue_template_versions")
    op.drop_table("venue_templates")
