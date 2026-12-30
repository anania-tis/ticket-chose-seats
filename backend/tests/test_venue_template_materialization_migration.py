import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "f1a2b3c4d5e6_add_venue_template_materialization.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location(
        "venue_template_materialization_migration",
        MIGRATION_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load venue-template materialization migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def _create_pre_migration_schema(connection):
    connection.exec_driver_sql(
        "CREATE TABLE venue_template_versions (id INTEGER PRIMARY KEY)"
    )
    connection.exec_driver_sql(
        "CREATE TABLE venues ("
        "id INTEGER PRIMARY KEY, "
        "key VARCHAR(80) NOT NULL UNIQUE, "
        "map_type VARCHAR(40) NOT NULL)"
    )
    connection.exec_driver_sql(
        "CREATE TABLE venue_sectors ("
        "id INTEGER PRIMARY KEY, "
        "venue_id INTEGER NOT NULL, "
        "code VARCHAR(20) NOT NULL, "
        "tier VARCHAR(30) NOT NULL, "
        "sort_order INTEGER NOT NULL, "
        "default_price_cents INTEGER NOT NULL, "
        "geometry JSON NOT NULL, "
        "CONSTRAINT uq_venue_sector_code UNIQUE (venue_id, code), "
        "FOREIGN KEY (venue_id) REFERENCES venues(id) ON DELETE CASCADE)"
    )
    connection.exec_driver_sql(
        "CREATE TABLE venue_seats ("
        "id INTEGER PRIMARY KEY, "
        "venue_sector_id INTEGER NOT NULL, "
        "row VARCHAR(5) NOT NULL, "
        "number INTEGER NOT NULL, "
        "geometry JSON NOT NULL, "
        "CONSTRAINT uq_venue_seat_position "
        "UNIQUE (venue_sector_id, row, number), "
        "FOREIGN KEY (venue_sector_id) REFERENCES venue_sectors(id) "
        "ON DELETE CASCADE)"
    )
    connection.exec_driver_sql(
        "CREATE TABLE events ("
        "id INTEGER PRIMARY KEY, "
        "template_version_id INTEGER NULL, "
        "venue_id INTEGER NULL, "
        "FOREIGN KEY (template_version_id) "
        "REFERENCES venue_template_versions(id) ON DELETE RESTRICT, "
        "FOREIGN KEY (venue_id) REFERENCES venues(id) ON DELETE RESTRICT)"
    )


def test_migration_preserves_legacy_rows_and_adds_materialization_schema():
    engine = create_engine("sqlite://")
    migration = load_migration()
    with engine.begin() as connection:
        _create_pre_migration_schema(connection)
        connection.execute(text("INSERT INTO venues VALUES (1, 'legacy', 'classic')"))
        connection.execute(
            text(
                "INSERT INTO venue_sectors VALUES "
                "(1, 1, 'A', 'lower', 0, 1000, '{}')"
            )
        )
        connection.execute(
            text("INSERT INTO venue_seats VALUES (1, 1, 'A', 1, '{}')")
        )
        connection.execute(text("INSERT INTO events VALUES (1, NULL, 1)"))

        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()

        legacy = connection.execute(
            text(
                "SELECT v.map_type, s.tier, seat.row "
                "FROM venues v "
                "JOIN venue_sectors s ON s.venue_id = v.id "
                "JOIN venue_seats seat ON seat.venue_sector_id = s.id "
                "WHERE v.id = 1"
            )
        ).one()
        assert tuple(legacy) == ("classic", "lower", "A")
        assert connection.scalar(
            text("SELECT template_materialization_id FROM events WHERE id = 1")
        ) is None
        assert inspect(connection).has_table("venue_template_materializations")
        assert inspect(connection).has_table("venue_surfaces")
        assert inspect(connection).has_table("venue_rows")

        venue_columns = {
            column["name"]: column
            for column in inspect(connection).get_columns("venues")
        }
        sector_columns = {
            column["name"]: column
            for column in inspect(connection).get_columns("venue_sectors")
        }
        seat_columns = {
            column["name"]: column
            for column in inspect(connection).get_columns("venue_seats")
        }
        assert venue_columns["map_type"]["nullable"]
        assert sector_columns["tier"]["nullable"]
        assert seat_columns["row"]["nullable"]
        assert seat_columns["row"]["type"].length == 5

        connection.execute(
            text("INSERT INTO venue_template_versions (id) VALUES (10)")
        )
        connection.execute(
            text(
                "INSERT INTO venue_template_materializations "
                "(id, template_version_id, venue_id, document_sha256, "
                "materializer_version, coordinate_system) "
                "VALUES (1, 10, 1, :hash, '1', 'normalized-top-left-v1')"
            ),
            {"hash": "a" * 64},
        )
        connection.execute(
            text(
                "UPDATE events SET template_version_id = 10, "
                "template_materialization_id = 1 WHERE id = 1"
            )
        )
        assert connection.scalar(
            text("SELECT template_materialization_id FROM events WHERE id = 1")
        ) == 1

    engine.dispose()


def test_downgrade_refuses_to_remove_materialized_data():
    engine = create_engine("sqlite://")
    migration = load_migration()

    with engine.begin() as connection:
        _create_pre_migration_schema(connection)
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()
        connection.execute(text("INSERT INTO venues VALUES (1, 'v1', NULL)"))
        connection.execute(text("INSERT INTO venue_template_versions VALUES (10)"))
        connection.execute(
            text(
                "INSERT INTO venue_template_materializations "
                "(template_version_id, venue_id, document_sha256, "
                "materializer_version, coordinate_system) "
                "VALUES (10, 1, :hash, '1', 'normalized-top-left-v1')"
            ),
            {"hash": "b" * 64},
        )
        with Operations.context(context), pytest.raises(RuntimeError):
            migration.downgrade()

        assert inspect(connection).has_table("venue_template_materializations")

    engine.dispose()
