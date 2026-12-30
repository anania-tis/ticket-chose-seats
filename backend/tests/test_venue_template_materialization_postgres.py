import importlib.util
import os
from pathlib import Path
import uuid

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError

from app.database.base import Base
from app.modules.admins.models import Admin
from app.modules.events.models import Event
from app.modules.venues.models import (
    Venue,
    VenueRow,
    VenueSector,
    VenueSeat,
    VenueSurface,
    VenueTemplate,
    VenueTemplateMaterialization,
    VenueTemplateVersion,
)


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "f1a2b3c4d5e6_add_venue_template_materialization.py"
)


def _load_migration():
    spec = importlib.util.spec_from_file_location(
        "venue_template_materialization_postgres_migration",
        MIGRATION_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load venue-template materialization migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


@pytest.fixture
def postgres_materialization_schema():
    database_url = os.getenv("TEST_POSTGRES_URL")
    if not database_url:
        pytest.skip("Set TEST_POSTGRES_URL to an isolated PostgreSQL test database.")

    engine = create_engine(database_url)
    schema_name = f"materialization_test_{uuid.uuid4().hex[:12]}"
    quoted_schema = f'"{schema_name}"'

    with engine.begin() as connection:
        database_name = connection.scalar(text("SELECT current_database()"))
        if "test" not in database_name.casefold():
            pytest.fail(
                "Refusing to run PostgreSQL trigger tests unless the database "
                "name contains 'test'."
            )
        connection.exec_driver_sql(f"CREATE SCHEMA {quoted_schema}")

    connection = engine.connect()
    connection.exec_driver_sql(f"SET search_path TO {quoted_schema}, public")
    connection.commit()
    try:
        Base.metadata.create_all(connection)
        connection.commit()
        migration = _load_migration()
        from alembic.migration import MigrationContext
        from alembic.operations import Operations

        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration._install_postgresql_immutability_triggers()
        connection.commit()
        yield connection
    finally:
        connection.close()
        with engine.begin() as cleanup:
            cleanup.exec_driver_sql(f"DROP SCHEMA {quoted_schema} CASCADE")
        engine.dispose()


def _seed_materialized_and_legacy_venues(connection):
    connection.execute(
        text("INSERT INTO venue_templates (key) VALUES ('materialized-template')")
    )
    template_id = connection.scalar(
        text("SELECT id FROM venue_templates WHERE key = 'materialized-template'")
    )
    connection.execute(
        text(
            "INSERT INTO venue_template_versions "
            "(template_id, version_number, schema_version, document, status, "
            "published_at) "
            "VALUES (:template_id, 1, '1.0', '{}', 'PUBLISHED', CURRENT_TIMESTAMP)"
        ),
        {"template_id": template_id},
    )
    version_id = connection.scalar(
        text(
            "SELECT id FROM venue_template_versions "
            "WHERE template_id = :template_id"
        ),
        {"template_id": template_id},
    )
    connection.execute(
        text(
            "INSERT INTO venues "
            "(key, name, category, map_type, canvas_width, canvas_height, court_geometry) "
            "VALUES ('materialized-v1', 'Materialized', 'sports', NULL, 1200, 900, '{}')"
        )
    )
    materialized_venue_id = connection.scalar(
        text("SELECT id FROM venues WHERE key = 'materialized-v1'")
    )
    connection.execute(
        text(
            "INSERT INTO venue_surfaces "
            "(venue_id, source_template_surface_id, name, sort_order, geometry) "
            "VALUES (:venue_id, 'surface-1', 'Surface', 0, '{}')"
        ),
        {"venue_id": materialized_venue_id},
    )
    surface_id = connection.scalar(
        text("SELECT id FROM venue_surfaces WHERE venue_id = :venue_id"),
        {"venue_id": materialized_venue_id},
    )
    connection.execute(
        text(
            "INSERT INTO venue_sectors "
            "(venue_id, surface_id, source_template_sector_id, code, name, tier, "
            "sort_order, default_price_cents, geometry) "
            "VALUES (:venue_id, :surface_id, 'sector-1', 'S1', 'Sector', NULL, "
            "0, 0, '{}')"
        ),
        {"venue_id": materialized_venue_id, "surface_id": surface_id},
    )
    sector_id = connection.scalar(
        text("SELECT id FROM venue_sectors WHERE venue_id = :venue_id"),
        {"venue_id": materialized_venue_id},
    )
    connection.execute(
        text(
            "INSERT INTO venue_rows "
            "(venue_sector_id, source_template_row_id, label, sort_order, geometry) "
            "VALUES (:sector_id, 'row-1', 'ROW-LABEL', 0, '{}')"
        ),
        {"sector_id": sector_id},
    )
    row_id = connection.scalar(
        text("SELECT id FROM venue_rows WHERE venue_sector_id = :sector_id"),
        {"sector_id": sector_id},
    )
    connection.execute(
        text(
            "INSERT INTO venue_seats "
            "(venue_sector_id, venue_row_id, source_template_seat_id, sort_order, "
            "row, number, geometry) "
            "VALUES (:sector_id, :row_id, 'seat-1', 0, NULL, 1, '{}')"
        ),
        {"sector_id": sector_id, "row_id": row_id},
    )
    seat_id = connection.scalar(
        text("SELECT id FROM venue_seats WHERE venue_row_id = :row_id"),
        {"row_id": row_id},
    )
    connection.execute(
        text(
            "INSERT INTO venue_template_materializations "
            "(template_version_id, venue_id, document_sha256, "
            "materializer_version, coordinate_system) "
            "VALUES (:version_id, :venue_id, :hash, '1', "
            "'normalized-top-left-v1')"
        ),
        {
            "version_id": version_id,
            "venue_id": materialized_venue_id,
            "hash": "d" * 64,
        },
    )
    connection.execute(
        text(
            "INSERT INTO venues "
            "(key, name, category, map_type, canvas_width, canvas_height, court_geometry) "
            "VALUES ('legacy-v1', 'Legacy', 'sports', 'classic', 1200, 900, '{}')"
        )
    )
    legacy_venue_id = connection.scalar(
        text("SELECT id FROM venues WHERE key = 'legacy-v1'")
    )
    connection.execute(
        text(
            "INSERT INTO venue_sectors "
            "(venue_id, code, name, tier, sort_order, default_price_cents, geometry) "
            "VALUES (:venue_id, 'L1', 'Legacy sector', 'lower', 0, 100, '{}')"
        ),
        {"venue_id": legacy_venue_id},
    )
    legacy_sector_id = connection.scalar(
        text("SELECT id FROM venue_sectors WHERE venue_id = :venue_id"),
        {"venue_id": legacy_venue_id},
    )
    connection.execute(
        text(
            "INSERT INTO venue_seats "
            "(venue_sector_id, row, number, geometry) "
            "VALUES (:sector_id, 'A', 1, '{}')"
        ),
        {"sector_id": legacy_sector_id},
    )
    legacy_seat_id = connection.scalar(
        text("SELECT id FROM venue_seats WHERE venue_sector_id = :sector_id"),
        {"sector_id": legacy_sector_id},
    )
    return {
        "materialized_venue_id": materialized_venue_id,
        "surface_id": surface_id,
        "sector_id": sector_id,
        "row_id": row_id,
        "seat_id": seat_id,
        "legacy_venue_id": legacy_venue_id,
        "legacy_sector_id": legacy_sector_id,
        "legacy_seat_id": legacy_seat_id,
    }


def _assert_statement_rejected(connection, statement: str, parameters=None):
    with pytest.raises(DBAPIError):
        with connection.begin_nested():
            connection.execute(text(statement), parameters or {})


def test_postgresql_triggers_block_direct_mutations_only_for_materialized_rows(
    postgres_materialization_schema,
):
    connection = postgres_materialization_schema
    ids = _seed_materialized_and_legacy_venues(connection)
    connection.commit()

    blocked_statements = [
        (
            "UPDATE venues SET name = 'changed' WHERE id = :id",
            {"id": ids["materialized_venue_id"]},
        ),
        (
            "DELETE FROM venues WHERE id = :id",
            {"id": ids["materialized_venue_id"]},
        ),
        (
            "UPDATE venue_surfaces SET name = 'changed' WHERE id = :id",
            {"id": ids["surface_id"]},
        ),
        (
            "DELETE FROM venue_surfaces WHERE id = :id",
            {"id": ids["surface_id"]},
        ),
        (
            "UPDATE venue_sectors SET name = 'changed' WHERE id = :id",
            {"id": ids["sector_id"]},
        ),
        (
            "DELETE FROM venue_sectors WHERE id = :id",
            {"id": ids["sector_id"]},
        ),
        (
            "UPDATE venue_rows SET label = 'changed' WHERE id = :id",
            {"id": ids["row_id"]},
        ),
        (
            "DELETE FROM venue_rows WHERE id = :id",
            {"id": ids["row_id"]},
        ),
        (
            "UPDATE venue_seats SET number = 2 WHERE id = :id",
            {"id": ids["seat_id"]},
        ),
        (
            "DELETE FROM venue_seats WHERE id = :id",
            {"id": ids["seat_id"]},
        ),
        (
            "UPDATE venue_template_materializations SET document_sha256 = :hash "
            "WHERE venue_id = :id",
            {"hash": "e" * 64, "id": ids["materialized_venue_id"]},
        ),
        (
            "DELETE FROM venue_template_materializations WHERE venue_id = :id",
            {"id": ids["materialized_venue_id"]},
        ),
    ]
    for statement, parameters in blocked_statements:
        _assert_statement_rejected(connection, statement, parameters)

    connection.execute(
        text("UPDATE venues SET name = 'legacy updated' WHERE id = :id"),
        {"id": ids["legacy_venue_id"]},
    )
    connection.execute(
        text("UPDATE venue_sectors SET name = 'legacy updated' WHERE id = :id"),
        {"id": ids["legacy_sector_id"]},
    )
    connection.execute(
        text(
            "UPDATE venue_sectors SET default_price_cents = 200 "
            "WHERE id = :id"
        ),
        {"id": ids["legacy_sector_id"]},
    )
    connection.execute(
        text("UPDATE venue_seats SET number = 2 WHERE id = :id"),
        {"id": ids["legacy_seat_id"]},
    )
    connection.execute(
        text("DELETE FROM venue_seats WHERE id = :id"),
        {"id": ids["legacy_seat_id"]},
    )
    connection.commit()

    assert connection.scalar(
        text("SELECT name FROM venues WHERE id = :id"),
        {"id": ids["legacy_venue_id"]},
    ) == "legacy updated"
    assert connection.scalar(
        text(
            "SELECT default_price_cents FROM venue_sectors WHERE id = :id"
        ),
        {"id": ids["legacy_sector_id"]},
    ) == 200
    assert connection.scalar(
        text("SELECT number FROM venue_seats WHERE id = :id"),
        {"id": ids["seat_id"]},
    ) == 1


def test_postgresql_materialized_sector_allows_only_price_updates(
    postgres_materialization_schema,
):
    connection = postgres_materialization_schema
    ids = _seed_materialized_and_legacy_venues(connection)
    connection.commit()

    connection.execute(
        text(
            "UPDATE venue_sectors SET default_price_cents = 2500 "
            "WHERE id = :id"
        ),
        {"id": ids["sector_id"]},
    )
    assert connection.scalar(
        text("SELECT default_price_cents FROM venue_sectors WHERE id = :id"),
        {"id": ids["sector_id"]},
    ) == 2500

    _assert_statement_rejected(
        connection,
        "UPDATE venue_sectors SET geometry = '{\"shape\":\"changed\"}' "
        "WHERE id = :id",
        {"id": ids["sector_id"]},
    )
    _assert_statement_rejected(
        connection,
        "UPDATE venue_sectors SET default_price_cents = 3000, "
        "geometry = '{\"shape\":\"changed\"}' WHERE id = :id",
        {"id": ids["sector_id"]},
    )

    assert connection.scalar(
        text("SELECT default_price_cents FROM venue_sectors WHERE id = :id"),
        {"id": ids["sector_id"]},
    ) == 2500
    assert connection.scalar(
        text("SELECT geometry FROM venue_sectors WHERE id = :id"),
        {"id": ids["sector_id"]},
    ) == {}


def test_postgresql_physical_inserts_after_materialization_are_rejected(
    postgres_materialization_schema,
):
    connection = postgres_materialization_schema
    ids = _seed_materialized_and_legacy_venues(connection)
    connection.commit()

    statements = [
        (
            "INSERT INTO venues "
            "(id, key, name, category, map_type, canvas_width, canvas_height, court_geometry) "
            "VALUES (:id, 'duplicate-materialized', 'x', 'sports', NULL, 10, 10, '{}')",
            {"id": ids["materialized_venue_id"]},
        ),
        (
            "INSERT INTO venue_surfaces "
            "(venue_id, source_template_surface_id, name, sort_order, geometry) "
            "VALUES (:venue_id, 'surface-new', 'New', 1, '{}')",
            {"venue_id": ids["materialized_venue_id"]},
        ),
        (
            "INSERT INTO venue_sectors "
            "(venue_id, code, name, tier, sort_order, default_price_cents, geometry) "
            "VALUES (:venue_id, 'S2', 'New', NULL, 1, 0, '{}')",
            {"venue_id": ids["materialized_venue_id"]},
        ),
        (
            "INSERT INTO venue_rows "
            "(venue_sector_id, source_template_row_id, label, sort_order, geometry) "
            "VALUES (:sector_id, 'row-new', 'B', 1, '{}')",
            {"sector_id": ids["sector_id"]},
        ),
        (
            "INSERT INTO venue_seats "
            "(venue_sector_id, venue_row_id, source_template_seat_id, sort_order, "
            "row, number, geometry) "
            "VALUES (:sector_id, :row_id, 'seat-new', 1, NULL, 2, '{}')",
            {"sector_id": ids["sector_id"], "row_id": ids["row_id"]},
        ),
    ]
    for statement, parameters in statements:
        _assert_statement_rejected(connection, statement, parameters)


def test_postgresql_triggers_check_both_sides_of_parent_transfers(
    postgres_materialization_schema,
):
    connection = postgres_materialization_schema
    ids = _seed_materialized_and_legacy_venues(connection)
    connection.execute(
        text(
            "INSERT INTO venue_rows "
            "(venue_sector_id, source_template_row_id, label, sort_order, geometry) "
            "VALUES (:sector_id, 'legacy-row', 'B', 1, '{}')"
        ),
        {"sector_id": ids["legacy_sector_id"]},
    )
    ids["legacy_row_id"] = connection.scalar(
        text(
            "SELECT id FROM venue_rows "
            "WHERE venue_sector_id = :sector_id "
            "AND source_template_row_id = 'legacy-row'"
        ),
        {"sector_id": ids["legacy_sector_id"]},
    )
    connection.execute(
        text(
            "INSERT INTO venue_surfaces "
            "(venue_id, source_template_surface_id, name, sort_order, geometry) "
            "VALUES (:venue_id, 'legacy-surface', 'Legacy', 0, '{}')"
        ),
        {"venue_id": ids["legacy_venue_id"]},
    )
    ids["legacy_surface_id"] = connection.scalar(
        text(
            "SELECT id FROM venue_surfaces "
            "WHERE venue_id = :venue_id "
            "AND source_template_surface_id = 'legacy-surface'"
        ),
        {"venue_id": ids["legacy_venue_id"]},
    )
    connection.commit()

    transfers = [
        (
            "UPDATE venue_surfaces SET venue_id = :new_parent WHERE id = :id",
            {"new_parent": ids["materialized_venue_id"], "id": ids["legacy_surface_id"]},
        ),
        (
            "UPDATE venue_surfaces SET venue_id = :new_parent WHERE id = :id",
            {"new_parent": ids["legacy_venue_id"], "id": ids["surface_id"]},
        ),
        (
            "UPDATE venue_sectors SET venue_id = :new_parent WHERE id = :id",
            {"new_parent": ids["materialized_venue_id"], "id": ids["legacy_sector_id"]},
        ),
        (
            "UPDATE venue_sectors SET venue_id = :new_parent WHERE id = :id",
            {"new_parent": ids["legacy_venue_id"], "id": ids["sector_id"]},
        ),
        (
            "UPDATE venue_rows SET venue_sector_id = :new_parent WHERE id = :id",
            {"new_parent": ids["sector_id"], "id": ids["legacy_row_id"]},
        ),
        (
            "UPDATE venue_rows SET venue_sector_id = :new_parent WHERE id = :id",
            {"new_parent": ids["legacy_sector_id"], "id": ids["row_id"]},
        ),
        (
            "UPDATE venue_seats SET venue_sector_id = :new_sector, "
            "venue_row_id = :new_row, row = NULL, "
            "source_template_seat_id = 'legacy-seat', sort_order = 1 "
            "WHERE id = :id",
            {
                "new_sector": ids["sector_id"],
                "new_row": ids["row_id"],
                "id": ids["legacy_seat_id"],
            },
        ),
        (
            "UPDATE venue_seats SET venue_sector_id = :new_sector, "
            "venue_row_id = :new_row WHERE id = :id",
            {
                "new_sector": ids["legacy_sector_id"],
                "new_row": ids["legacy_row_id"],
                "id": ids["seat_id"],
            },
        ),
    ]
    for statement, parameters in transfers:
        _assert_statement_rejected(connection, statement, parameters)
