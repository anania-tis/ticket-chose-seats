from datetime import datetime, timezone

import pytest
from sqlalchemy import create_engine, event as sqlalchemy_event
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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


@pytest.fixture
def materialization_db():
    engine = create_engine("sqlite://")

    @sqlalchemy_event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(
        engine,
        tables=[
            Admin.__table__,
            VenueTemplate.__table__,
            VenueTemplateVersion.__table__,
            Venue.__table__,
            VenueTemplateMaterialization.__table__,
            VenueSurface.__table__,
            VenueSector.__table__,
            VenueRow.__table__,
            VenueSeat.__table__,
            Event.__table__,
        ],
    )
    db = Session(engine, expire_on_commit=False)
    yield db
    db.close()
    engine.dispose()


def _published_version(db: Session, key: str) -> VenueTemplateVersion:
    template = VenueTemplate(key=key)
    db.add(template)
    db.flush()
    version = VenueTemplateVersion(
        template_id=template.id,
        version_number=1,
        schema_version="1.0",
        document={},
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db.add(version)
    db.flush()
    return version


def _venue(db: Session, key: str, *, map_type: str | None) -> Venue:
    venue = Venue(
        key=key,
        name=key,
        category="sports",
        map_type=map_type,
        canvas_width=1200,
        canvas_height=900,
        court_geometry={},
    )
    db.add(venue)
    db.flush()
    return venue


def _materialized_tree(db: Session, version: VenueTemplateVersion, key: str):
    venue = _venue(db, key, map_type=None)
    surface = VenueSurface(
        venue_id=venue.id,
        source_template_surface_id="surface-court",
        name="Court",
        sort_order=0,
        geometry={"shape": "polygon", "points": [{"x": 0.1, "y": 0.2}]},
    )
    db.add(surface)
    db.flush()
    sector = VenueSector(
        venue_id=venue.id,
        surface_id=surface.id,
        source_template_sector_id="sector-east",
        code="E",
        name="East",
        tier=None,
        sort_order=0,
        default_price_cents=0,
        geometry={"shape": "arc"},
    )
    db.add(sector)
    db.flush()
    row = VenueRow(
        venue_sector_id=sector.id,
        source_template_row_id="row-east-a",
        label="ROW-OVER-FIVE",
        sort_order=0,
        geometry={"shape": "polyline"},
    )
    db.add(row)
    db.flush()
    seat = VenueSeat(
        venue_sector_id=sector.id,
        venue_row_id=row.id,
        source_template_seat_id="seat-east-a-1",
        sort_order=0,
        row=None,
        number=1,
        geometry={
            "position": {"x": 0.75, "y": 0.4},
            "orientation_deg": 90,
        },
    )
    db.add(seat)
    db.flush()
    materialization = VenueTemplateMaterialization(
        template_version_id=version.id,
        venue_id=venue.id,
        document_sha256="a" * 64,
        materializer_version="1",
        coordinate_system="normalized-top-left-v1",
    )
    db.add(materialization)
    db.flush()
    return venue, surface, sector, row, seat, materialization


def test_materialization_preserves_source_ids_and_full_row_label(materialization_db):
    db = materialization_db
    version = _published_version(db, "arena-template")
    venue, surface, sector, row, seat, materialization = _materialized_tree(
        db,
        version,
        "arena-v1",
    )
    event = Event(
        name="Versioned event",
        venue="Arena",
        starts_at=datetime.now(timezone.utc),
        template_key="arena-template",
        template_version_id=version.id,
        venue_id=venue.id,
        template_materialization_id=materialization.id,
    )
    db.add(event)
    db.commit()

    assert materialization.template_version_id == version.id
    assert materialization.venue_id == venue.id
    assert surface.source_template_surface_id == "surface-court"
    assert sector.source_template_sector_id == "sector-east"
    assert row.source_template_row_id == "row-east-a"
    assert row.label == "ROW-OVER-FIVE"
    assert seat.source_template_seat_id == "seat-east-a-1"
    assert seat.row is None
    assert event.template_materialization_id == materialization.id


def test_one_materialization_per_version_and_per_venue(materialization_db):
    db = materialization_db
    version = _published_version(db, "arena-template")
    venue, _surface, _sector, _row, _seat, materialization = _materialized_tree(
        db,
        version,
        "arena-v1",
    )
    db.commit()
    other_venue = _venue(db, "arena-v2", map_type=None)
    db.commit()

    db.add(
        VenueTemplateMaterialization(
            template_version_id=version.id,
            venue_id=other_venue.id,
            document_sha256="b" * 64,
            materializer_version="1",
            coordinate_system="normalized-top-left-v1",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    other_version = _published_version(db, "other-template")
    db.commit()
    db.add(
        VenueTemplateMaterialization(
            template_version_id=other_version.id,
            venue_id=venue.id,
            document_sha256="c" * 64,
            materializer_version="1",
            coordinate_system="normalized-top-left-v1",
        )
    )
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()
    assert db.get(VenueTemplateMaterialization, materialization.id) is not None


def test_event_materialization_foreign_key_requires_matching_version_and_venue(
    materialization_db,
):
    db = materialization_db
    version = _published_version(db, "arena-template")
    venue, _surface, _sector, _row, _seat, materialization = _materialized_tree(
        db,
        version,
        "arena-v1",
    )
    other_venue = _venue(db, "unrelated-venue", map_type=None)
    event = Event(
        name="Mismatched event",
        venue="Arena",
        starts_at=datetime.now(timezone.utc),
        template_key="arena-template",
        template_version_id=version.id,
        venue_id=other_venue.id,
        template_materialization_id=materialization.id,
    )
    db.add(event)

    with pytest.raises(IntegrityError):
        db.commit()


def test_legacy_venue_fields_remain_populated_and_valid(materialization_db):
    db = materialization_db
    venue = _venue(db, "legacy-arena", map_type="basketball-arena")
    sector = VenueSector(
        venue_id=venue.id,
        code="L1",
        name="Lower",
        tier="lower",
        sort_order=0,
        default_price_cents=1000,
        geometry={},
    )
    db.add(sector)
    db.flush()
    seat = VenueSeat(
        venue_sector_id=sector.id,
        row="A",
        number=1,
        geometry={},
    )
    db.add(seat)
    db.commit()

    assert venue.map_type == "basketball-arena"
    assert sector.tier == "lower"
    assert seat.row == "A"
    assert seat.venue_row_id is None


def test_seat_row_and_sector_foreign_keys_must_match(materialization_db):
    db = materialization_db
    version = _published_version(db, "arena-template")
    venue, _surface, _sector, row, _seat, _materialization = _materialized_tree(
        db,
        version,
        "arena-v1",
    )
    other_venue = _venue(db, "other-arena", map_type=None)
    other_sector = VenueSector(
        venue_id=other_venue.id,
        code="O",
        name="Other",
        tier=None,
        sort_order=0,
        default_price_cents=0,
        geometry={},
    )
    db.add(other_sector)
    db.flush()
    invalid_seat = VenueSeat(
        venue_sector_id=other_sector.id,
        venue_row_id=row.id,
        source_template_seat_id="foreign-seat",
        sort_order=0,
        row=None,
        number=1,
        geometry={},
    )
    db.add(invalid_seat)

    with pytest.raises(IntegrityError):
        db.commit()
