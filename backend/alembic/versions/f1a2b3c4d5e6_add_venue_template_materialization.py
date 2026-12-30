"""add versioned venue materialization structure

Revision ID: f1a2b3c4d5e6
Revises: e8f9a0b1c2d3
Create Date: 2026-12-28

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "f1a2b3c4d5e6"
down_revision: Union[str, Sequence[str], None] = "e8f9a0b1c2d3"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


_PHYSICAL_TABLES = (
    "venues",
    "venue_surfaces",
    "venue_sectors",
    "venue_rows",
    "venue_seats",
)


def _install_postgresql_immutability_triggers() -> None:
    op.execute(
        """
        CREATE OR REPLACE FUNCTION guard_materialized_venue_physical_mutation()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            old_data jsonb;
            new_data jsonb;
            old_venue_id integer;
            new_venue_id integer;
            parent_id integer;
        BEGIN
            IF TG_OP <> 'INSERT' THEN
                old_data := to_jsonb(OLD);
                IF TG_TABLE_NAME = 'venues' THEN
                    old_venue_id := (old_data ->> 'id')::integer;
                ELSIF TG_TABLE_NAME IN ('venue_surfaces', 'venue_sectors') THEN
                    old_venue_id := (old_data ->> 'venue_id')::integer;
                ELSE
                    parent_id := (old_data ->> 'venue_sector_id')::integer;
                    SELECT venue_id INTO old_venue_id
                    FROM venue_sectors
                    WHERE id = parent_id;
                END IF;
            END IF;

            IF TG_OP <> 'DELETE' THEN
                new_data := to_jsonb(NEW);
                IF TG_TABLE_NAME = 'venues' THEN
                    new_venue_id := (new_data ->> 'id')::integer;
                ELSIF TG_TABLE_NAME IN ('venue_surfaces', 'venue_sectors') THEN
                    new_venue_id := (new_data ->> 'venue_id')::integer;
                ELSE
                    parent_id := (new_data ->> 'venue_sector_id')::integer;
                    SELECT venue_id INTO new_venue_id
                    FROM venue_sectors
                    WHERE id = parent_id;
                END IF;
            END IF;

            IF (
                old_venue_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM venue_template_materializations
                    WHERE venue_id = old_venue_id
                )
            ) OR (
                new_venue_id IS NOT NULL
                AND EXISTS (
                    SELECT 1 FROM venue_template_materializations
                    WHERE venue_id = new_venue_id
                )
            ) THEN
                IF TG_TABLE_NAME = 'venue_sectors'
                    AND TG_OP = 'UPDATE'
                    AND old_data - 'default_price_cents'
                        = new_data - 'default_price_cents'
                THEN
                    RETURN NEW;
                END IF;

                RAISE EXCEPTION
                    'physical rows of a materialized venue are immutable'
                    USING ERRCODE = '55000';
            END IF;

            IF TG_OP = 'DELETE' THEN
                RETURN OLD;
            END IF;
            RETURN NEW;
        END;
        $$;
        """
    )

    for table_name in _PHYSICAL_TABLES:
        trigger_name = f"trg_{table_name}_materialization_immutable"
        op.execute(
            f"""
            CREATE TRIGGER {trigger_name}
            BEFORE INSERT OR UPDATE OR DELETE ON {table_name}
            FOR EACH ROW
            EXECUTE FUNCTION guard_materialized_venue_physical_mutation()
            """
        )

    op.execute(
        """
        CREATE OR REPLACE FUNCTION guard_venue_template_materialization()
        RETURNS trigger
        LANGUAGE plpgsql
        AS $$
        DECLARE
            version_status varchar(20);
        BEGIN
            IF TG_OP = 'INSERT' THEN
                SELECT status INTO version_status
                FROM venue_template_versions
                WHERE id = NEW.template_version_id;

                IF version_status IS DISTINCT FROM 'PUBLISHED' THEN
                    RAISE EXCEPTION
                        'only PUBLISHED template versions can be materialized'
                        USING ERRCODE = '23514';
                END IF;
                RETURN NEW;
            END IF;

            RAISE EXCEPTION
                'venue template materializations are immutable'
                USING ERRCODE = '55000';
        END;
        $$;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_venue_template_materializations_immutable
        BEFORE UPDATE OR DELETE ON venue_template_materializations
        FOR EACH ROW
        EXECUTE FUNCTION guard_venue_template_materialization()
        """
    )


def _drop_postgresql_immutability_triggers() -> None:
    for table_name in _PHYSICAL_TABLES:
        op.execute(
            f"DROP TRIGGER IF EXISTS "
            f"trg_{table_name}_materialization_immutable ON {table_name}"
        )
    op.execute(
        "DROP TRIGGER IF EXISTS "
        "trg_venue_template_materializations_immutable "
        "ON venue_template_materializations"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS guard_materialized_venue_physical_mutation()"
    )
    op.execute(
        "DROP FUNCTION IF EXISTS guard_venue_template_materialization()"
    )


def upgrade() -> None:
    op.create_table(
        "venue_template_materializations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("template_version_id", sa.Integer(), nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=False),
        sa.Column("document_sha256", sa.String(length=64), nullable=False),
        sa.Column("materializer_version", sa.String(length=40), nullable=False),
        sa.Column("coordinate_system", sa.String(length=40), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint(
            "length(document_sha256) = 64",
            name="ck_venue_template_materialization_document_sha256",
        ),
        sa.ForeignKeyConstraint(
            ["template_version_id"],
            ["venue_template_versions.id"],
            name="fk_venue_template_materialization_version",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venues.id"],
            name="fk_venue_template_materialization_venue",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "template_version_id",
            name="uq_venue_template_materialization_version",
        ),
        sa.UniqueConstraint(
            "venue_id",
            name="uq_venue_template_materialization_venue",
        ),
        sa.UniqueConstraint(
            "id",
            "template_version_id",
            "venue_id",
            name="uq_venue_template_materialization_event_ref",
        ),
    )

    op.create_table(
        "venue_surfaces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("venue_id", sa.Integer(), nullable=False),
        sa.Column("source_template_surface_id", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("geometry", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["venue_id"],
            ["venues.id"],
            name="fk_venue_surfaces_venue_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "venue_id",
            "source_template_surface_id",
            name="uq_venue_surface_template_source",
        ),
        sa.UniqueConstraint("id", "venue_id", name="uq_venue_surface_id_venue"),
    )
    op.create_index("ix_venue_surfaces_venue_id", "venue_surfaces", ["venue_id"])

    op.create_table(
        "venue_rows",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("venue_sector_id", sa.Integer(), nullable=False),
        sa.Column("source_template_row_id", sa.String(length=100), nullable=False),
        sa.Column("label", sa.String(length=20), nullable=False),
        sa.Column("sort_order", sa.Integer(), nullable=False),
        sa.Column("geometry", sa.JSON(), nullable=False),
        sa.ForeignKeyConstraint(
            ["venue_sector_id"],
            ["venue_sectors.id"],
            name="fk_venue_rows_venue_sector_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "venue_sector_id",
            "source_template_row_id",
            name="uq_venue_row_template_source",
        ),
        sa.UniqueConstraint(
            "id",
            "venue_sector_id",
            name="uq_venue_row_id_sector",
        ),
    )
    op.create_index(
        "ix_venue_rows_venue_sector_id",
        "venue_rows",
        ["venue_sector_id"],
    )

    with op.batch_alter_table("venues") as batch_op:
        batch_op.alter_column(
            "map_type",
            existing_type=sa.String(length=40),
            nullable=True,
        )

    with op.batch_alter_table("venue_sectors") as batch_op:
        batch_op.alter_column(
            "tier",
            existing_type=sa.String(length=30),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column("surface_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "source_template_sector_id",
                sa.String(length=100),
                nullable=True,
            )
        )
        batch_op.create_unique_constraint(
            "uq_venue_sector_template_source",
            ["venue_id", "source_template_sector_id"],
        )
        batch_op.create_foreign_key(
            "fk_venue_sector_surface_same_venue",
            "venue_surfaces",
            ["surface_id", "venue_id"],
            ["id", "venue_id"],
            ondelete="RESTRICT",
        )
    op.create_index(
        "ix_venue_sectors_surface_id",
        "venue_sectors",
        ["surface_id"],
    )

    with op.batch_alter_table("venue_seats") as batch_op:
        batch_op.alter_column(
            "row",
            existing_type=sa.String(length=5),
            nullable=True,
        )
        batch_op.add_column(
            sa.Column("venue_row_id", sa.Integer(), nullable=True)
        )
        batch_op.add_column(
            sa.Column(
                "source_template_seat_id",
                sa.String(length=100),
                nullable=True,
            )
        )
        batch_op.add_column(
            sa.Column("sort_order", sa.Integer(), nullable=True)
        )
        batch_op.create_unique_constraint(
            "uq_venue_seat_template_position",
            ["venue_row_id", "number"],
        )
        batch_op.create_unique_constraint(
            "uq_venue_seat_template_source",
            ["venue_row_id", "source_template_seat_id"],
        )
        batch_op.create_foreign_key(
            "fk_venue_seat_row_same_sector",
            "venue_rows",
            ["venue_row_id", "venue_sector_id"],
            ["id", "venue_sector_id"],
            ondelete="RESTRICT",
        )
        batch_op.create_check_constraint(
            "ck_venue_seat_legacy_or_template_row",
            "(venue_row_id IS NULL AND row IS NOT NULL "
            "AND source_template_seat_id IS NULL AND sort_order IS NULL) "
            "OR (venue_row_id IS NOT NULL AND row IS NULL "
            "AND source_template_seat_id IS NOT NULL AND sort_order IS NOT NULL)",
        )
        batch_op.create_check_constraint(
            "ck_venue_seat_sort_order_non_negative",
            "sort_order IS NULL OR sort_order >= 0",
        )
    op.create_index(
        "ix_venue_seats_venue_row_id",
        "venue_seats",
        ["venue_row_id"],
    )

    with op.batch_alter_table("events") as batch_op:
        batch_op.add_column(
            sa.Column("template_materialization_id", sa.Integer(), nullable=True)
        )
        batch_op.create_foreign_key(
            "fk_events_template_materialization_match",
            "venue_template_materializations",
            [
                "template_materialization_id",
                "template_version_id",
                "venue_id",
            ],
            ["id", "template_version_id", "venue_id"],
            ondelete="RESTRICT",
        )
        batch_op.create_check_constraint(
            "ck_events_materialization_requires_version_and_venue",
            "template_materialization_id IS NULL "
            "OR (template_version_id IS NOT NULL AND venue_id IS NOT NULL)",
        )
    op.create_index(
        "ix_events_template_materialization_id",
        "events",
        ["template_materialization_id"],
    )

    if op.get_bind().dialect.name == "postgresql":
        _install_postgresql_immutability_triggers()


def downgrade() -> None:
    connection = op.get_bind()
    retained_data = connection.scalar(
        sa.text(
            "SELECT "
            "(SELECT count(*) FROM venue_template_materializations) + "
            "(SELECT count(*) FROM venue_surfaces) + "
            "(SELECT count(*) FROM venue_rows) + "
            "(SELECT count(*) FROM venue_sectors "
            " WHERE surface_id IS NOT NULL "
            " OR source_template_sector_id IS NOT NULL) + "
            "(SELECT count(*) FROM venue_seats "
            " WHERE row IS NULL OR venue_row_id IS NOT NULL "
            " OR source_template_seat_id IS NOT NULL "
            " OR sort_order IS NOT NULL) + "
            "(SELECT count(*) FROM events "
            " WHERE template_materialization_id IS NOT NULL) + "
            "(SELECT count(*) FROM venues WHERE map_type IS NULL) + "
            "(SELECT count(*) FROM venue_sectors WHERE tier IS NULL)"
        )
    )
    if retained_data:
        raise RuntimeError(
            "Cannot downgrade while materializations, source geometry, "
            "or nullable physical fields are in use."
        )

    if connection.dialect.name == "postgresql":
        _drop_postgresql_immutability_triggers()

    op.drop_index(
        "ix_events_template_materialization_id",
        table_name="events",
    )
    with op.batch_alter_table("events") as batch_op:
        batch_op.drop_constraint(
            "ck_events_materialization_requires_version_and_venue",
            type_="check",
        )
        batch_op.drop_constraint(
            "fk_events_template_materialization_match",
            type_="foreignkey",
        )
        batch_op.drop_column("template_materialization_id")

    op.drop_index("ix_venue_seats_venue_row_id", table_name="venue_seats")
    with op.batch_alter_table("venue_seats") as batch_op:
        batch_op.drop_constraint(
            "ck_venue_seat_sort_order_non_negative",
            type_="check",
        )
        batch_op.drop_constraint(
            "ck_venue_seat_legacy_or_template_row",
            type_="check",
        )
        batch_op.drop_constraint(
            "fk_venue_seat_row_same_sector",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "uq_venue_seat_template_source",
            type_="unique",
        )
        batch_op.drop_constraint(
            "uq_venue_seat_template_position",
            type_="unique",
        )
        batch_op.drop_column("sort_order")
        batch_op.drop_column("source_template_seat_id")
        batch_op.drop_column("venue_row_id")
        batch_op.alter_column(
            "row",
            existing_type=sa.String(length=5),
            nullable=False,
        )

    op.drop_index("ix_venue_sectors_surface_id", table_name="venue_sectors")
    with op.batch_alter_table("venue_sectors") as batch_op:
        batch_op.drop_constraint(
            "fk_venue_sector_surface_same_venue",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "uq_venue_sector_template_source",
            type_="unique",
        )
        batch_op.drop_column("source_template_sector_id")
        batch_op.drop_column("surface_id")
        batch_op.alter_column(
            "tier",
            existing_type=sa.String(length=30),
            nullable=False,
        )

    with op.batch_alter_table("venues") as batch_op:
        batch_op.alter_column(
            "map_type",
            existing_type=sa.String(length=40),
            nullable=False,
        )

    op.drop_index("ix_venue_rows_venue_sector_id", table_name="venue_rows")
    op.drop_table("venue_rows")
    op.drop_index("ix_venue_surfaces_venue_id", table_name="venue_surfaces")
    op.drop_table("venue_surfaces")
    op.drop_table("venue_template_materializations")
