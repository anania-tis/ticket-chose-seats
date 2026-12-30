import importlib.util
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, event as sqlalchemy_event, inspect, text
from sqlalchemy.exc import IntegrityError


MIGRATION_PATH = (
    Path(__file__).parents[1]
    / "alembic"
    / "versions"
    / "e8f9a0b1c2d3_add_event_template_version.py"
)


def load_migration():
    spec = importlib.util.spec_from_file_location(
        "event_template_version_migration",
        MIGRATION_PATH,
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("Could not load event-template version migration.")
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    return migration


def test_migration_preserves_legacy_events_and_restricts_version_deletion():
    engine = create_engine("sqlite://")

    @sqlalchemy_event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    migration = load_migration()

    with engine.begin() as connection:
        connection.exec_driver_sql(
            "CREATE TABLE venue_template_versions (id INTEGER PRIMARY KEY)"
        )
        connection.exec_driver_sql(
            "CREATE TABLE events ("
            "id INTEGER PRIMARY KEY, "
            "name VARCHAR(150) NOT NULL, "
            "template_key VARCHAR(80) NOT NULL, "
            "venue_id INTEGER NULL)"
        )
        connection.execute(
            text(
                "INSERT INTO events (id, name, template_key) "
                "VALUES (1, 'Legacy event', 'classic-seating')"
            )
        )
        context = MigrationContext.configure(connection)
        with Operations.context(context):
            migration.upgrade()

        legacy_event = connection.execute(
            text(
                "SELECT id, template_version_id FROM events WHERE id = 1"
            )
        ).one()
        assert legacy_event.template_version_id is None
        assert "template_version_id" in {
            column["name"] for column in inspect(connection).get_columns("events")
        }

        connection.execute(
            text("INSERT INTO venue_template_versions (id) VALUES (10)")
        )
        connection.execute(
            text(
                "UPDATE events SET template_version_id = 10 WHERE id = 1"
            )
        )
        with pytest.raises(IntegrityError):
            connection.execute(
                text("DELETE FROM venue_template_versions WHERE id = 10")
            )
        with pytest.raises(RuntimeError):
            with Operations.context(context):
                migration.downgrade()

        assert connection.scalar(
            text("SELECT template_version_id FROM events WHERE id = 1")
        ) == 10
        connection.execute(
            text("UPDATE events SET template_version_id = NULL WHERE id = 1")
        )
        with Operations.context(context):
            migration.downgrade()

        assert "template_version_id" not in {
            column["name"] for column in inspect(connection).get_columns("events")
        }
        assert connection.scalar(text("SELECT id FROM events WHERE id = 1")) == 1

    engine.dispose()
