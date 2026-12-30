import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def load_migration(filename: str):
    spec = importlib.util.spec_from_file_location(
        f"migration_{filename.removesuffix('.py')}",
        Path(__file__).parents[1] / "alembic" / "versions" / filename,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load migration {filename}.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_migration_is_additive_and_refuses_to_drop_template_data():
    engine = create_engine("sqlite://")
    migration = load_migration(
        "c4e5f6a7b890_add_venue_template_versions.py"
    )
    timestamp_migration = load_migration(
        "d5e6f7a8b901_add_template_validation_timestamp.py"
    )
    legacy_tables = (
        "venues",
        "venue_sectors",
        "venue_seats",
        "event_seats",
        "events",
        "tickets",
    )

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE admins (id INTEGER PRIMARY KEY)"
        )
        for table_name in legacy_tables:
            connection.exec_driver_sql(
                f"CREATE TABLE {table_name} (id INTEGER PRIMARY KEY)"
            )
            connection.exec_driver_sql(
                f"INSERT INTO {table_name} (id) VALUES (1)"
            )
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()

        connection.execute(
            text(
                "INSERT INTO venue_templates (key) "
                "VALUES ('historical-template')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO venue_template_versions "
                "(template_id, version_number, schema_version, document, status) "
                "VALUES (1, 1, '1.0', '{}', 'DRAFT')"
            )
        )
        with Operations.context(context):
            timestamp_migration.upgrade()

        table_names = set(inspect(connection).get_table_names())
        assert "venue_templates" in table_names
        assert "venue_template_versions" in table_names
        assert "validated_at" in {
            column["name"]
            for column in inspect(connection).get_columns("venue_template_versions")
        }
        assert set(legacy_tables).issubset(table_names)
        assert all(
            connection.scalar(text(f"SELECT count(*) FROM {table_name}")) == 1
            for table_name in legacy_tables
        )

        connection.execute(
            text(
                "UPDATE venue_template_versions "
                "SET status = 'VALIDATED', validated_at = CURRENT_TIMESTAMP "
                "WHERE template_id = 1 AND version_number = 1"
            )
        )
        with Operations.context(context), pytest.raises(RuntimeError):
            timestamp_migration.downgrade()

        assert "validated_at" in {
            column["name"]
            for column in inspect(connection).get_columns("venue_template_versions")
        }
        connection.execute(
            text(
                "UPDATE venue_template_versions "
                "SET status = 'DRAFT', validated_at = NULL "
                "WHERE template_id = 1 AND version_number = 1"
            )
        )
        with Operations.context(context):
            timestamp_migration.downgrade()

        with Operations.context(context), pytest.raises(RuntimeError):
            migration.downgrade()

        assert inspect(connection).has_table("venue_templates")
        connection.execute(
            text(
                "DELETE FROM venue_template_versions "
                "WHERE template_id = 1 AND version_number = 1"
            )
        )
        connection.execute(
            text("DELETE FROM venue_templates WHERE id = 1")
        )
        with Operations.context(context):
            migration.downgrade()

        assert not inspect(connection).has_table("venue_templates")
        assert not inspect(connection).has_table("venue_template_versions")
        assert set(legacy_tables).issubset(inspect(connection).get_table_names())

    engine.dispose()
