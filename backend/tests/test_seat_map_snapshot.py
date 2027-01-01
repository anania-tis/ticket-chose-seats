from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import BigInteger, create_engine
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.base import Base
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.events.models import Event
from app.modules.orders.models import Order
from app.modules.outbox.models import OutboxEvent
from app.modules.seats import router as seats_router
from app.modules.seats.controller import get_event_seat_map, get_event_seats_by_sector
from app.modules.seats.models import Seat
from app.modules.seats.schemas import EventSeatMapResponse
from app.modules.sectors.models import Sector
from app.modules.sectors.controller import get_sectors_by_event
from app.modules.sectors.schemas import SectorResponse
from app.modules.tickets.models import Ticket
from app.modules.venues.models import (
    EventSeat,
    Venue,
    VenueRow,
    VenueSeat,
    VenueSector,
    VenueSurface,
    VenueTemplate,
    VenueTemplateMaterialization,
    VenueTemplateVersion,
)


@compiles(BigInteger, "sqlite")
def _compile_bigint_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


@pytest.fixture
def seat_map_db():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)

    venue = Venue(
        key="snapshot-test-venue",
        name="Snapshot Test Venue",
        category="sports",
        map_type="arena-bowl",
        canvas_width=1200,
        canvas_height=900,
        court_geometry={"shape": "court"},
    )
    db.add(venue)
    db.flush()

    template = VenueTemplate(key=venue.key)
    db.add(template)
    db.flush()
    template_version = VenueTemplateVersion(
        template_id=template.id,
        version_number=1,
        schema_version="1.0",
        document={},
        status="PUBLISHED",
        published_at=datetime.now(timezone.utc),
    )
    db.add(template_version)
    db.flush()
    materialization = VenueTemplateMaterialization(
        template_version_id=template_version.id,
        venue_id=venue.id,
        document_sha256="a" * 64,
        materializer_version="test",
        coordinate_system="normalized-top-left-v1",
    )
    db.add(materialization)
    db.flush()

    surface = VenueSurface(
        venue_id=venue.id,
        source_template_surface_id="floor",
        name="Floor",
        sort_order=0,
        geometry={
            "shape": "rectangle",
            "center": {"x": 0.5, "y": 0.5},
            "width": 0.4,
            "height": 0.3,
            "rotation_deg": 0,
        },
    )
    template_event = Event(
        name="Template Event",
        venue=venue.name,
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        template_key=venue.key,
        venue_id=venue.id,
        template_version_id=template_version.id,
        template_materialization_id=materialization.id,
    )
    legacy_event = Event(
        name="Legacy Event",
        venue="Legacy Venue",
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        template_key="classic-seating",
    )
    db.add_all([surface, template_event, legacy_event])
    db.flush()

    template_sector = VenueSector(
        venue_id=venue.id,
        surface_id=surface.id,
        code="E01",
        name="East",
        tier="lower",
        sort_order=1,
        default_price_cents=10_000,
        geometry={
            "shape": "polygon",
            "points": [
                {"x": 0.1, "y": 0.2},
                {"x": 0.3, "y": 0.2},
                {"x": 0.2, "y": 0.4},
            ],
        },
    )
    legacy_sector = Sector(
        event_id=legacy_event.id,
        name="Floor",
        price_cents=7_500,
    )
    legacy_venue = Venue(
        key="snapshot-legacy-venue",
        name="Snapshot Legacy Venue",
        category="sports",
        map_type="classic",
        canvas_width=1200,
        canvas_height=900,
        court_geometry={},
    )
    db.add_all([template_sector, legacy_sector, legacy_venue])
    db.flush()

    legacy_venue_event = Event(
        name="Legacy Venue Event",
        venue=legacy_venue.name,
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        template_key=legacy_venue.key,
        venue_id=legacy_venue.id,
    )
    legacy_venue_sector = VenueSector(
        venue_id=legacy_venue.id,
        code="B01",
        name="Balcony",
        sort_order=0,
        default_price_cents=9_000,
        geometry={
            "cx": 600,
            "cy": 250,
            "width": 200,
            "height": 100,
            "rotation": 0,
            "shape": "arc",
        },
    )
    db.add_all([legacy_venue_event, legacy_venue_sector])
    db.flush()
    legacy_venue_seat = VenueSeat(
        venue_sector_id=legacy_venue_sector.id,
        row="B",
        number=3,
        geometry={"angle": 0.1, "radius": 0.5},
    )
    db.add(legacy_venue_seat)
    db.flush()
    legacy_event_seat = EventSeat(
        event_id=legacy_venue_event.id,
        venue_seat_id=legacy_venue_seat.id,
        price_cents=9_500,
        status="FREE",
    )
    db.add(legacy_event_seat)

    template_row = VenueRow(
        venue_sector_id=template_sector.id,
        source_template_row_id="row-east-a",
        label="AA",
        sort_order=2,
        geometry={
            "shape": "polyline",
            "points": [{"x": 0.12, "y": 0.3}, {"x": 0.28, "y": 0.3}],
        },
    )
    db.add(template_row)
    db.flush()
    template_seat = VenueSeat(
        venue_sector_id=template_sector.id,
        venue_row_id=template_row.id,
        source_template_seat_id="east-aa-1",
        sort_order=0,
        row=None,
        number=1,
        geometry={
            "position": {"x": 0.2, "y": 0.3},
            "orientation_deg": 0,
        },
    )
    second_template_seat = VenueSeat(
        venue_sector_id=template_sector.id,
        venue_row_id=template_row.id,
        source_template_seat_id="east-aa-2",
        sort_order=1,
        row=None,
        number=2,
        geometry={
            "position": {"x": 0.22, "y": 0.3},
            "orientation_deg": 0,
        },
    )
    no_geometry_row = VenueRow(
        venue_sector_id=template_sector.id,
        source_template_row_id="row-east-b",
        label="BB",
        sort_order=3,
        geometry={},
    )
    db.add(no_geometry_row)
    db.flush()
    no_geometry_seat = VenueSeat(
        venue_sector_id=template_sector.id,
        venue_row_id=no_geometry_row.id,
        source_template_seat_id="east-bb-1",
        sort_order=0,
        row=None,
        number=1,
        geometry={},
    )
    legacy_seat = Seat(
        sector_id=legacy_sector.id,
        row="A",
        number=1,
        status="FREE",
    )
    db.add_all([template_row, legacy_seat])
    db.add_all([template_seat, second_template_seat])
    db.add(no_geometry_seat)
    db.flush()
    db.add_all([
        EventSeat(
            event_id=template_event.id,
            venue_seat_id=template_seat.id,
            price_cents=12_500,
            status="BLOCKED",
        ),
        EventSeat(
            event_id=template_event.id,
            venue_seat_id=second_template_seat.id,
            price_cents=15_000,
            status="FREE",
        ),
        EventSeat(
            event_id=template_event.id,
            venue_seat_id=no_geometry_seat.id,
            price_cents=20_000,
            status="SOLD",
        ),
    ])
    db.commit()

    yield (
        db,
        template_event,
        legacy_event,
        template_sector,
        legacy_venue_event,
    )

    db.close()
    engine.dispose()


def test_snapshot_includes_versioned_rows_seat_geometry_price_and_state(seat_map_db):
    db, template_event, _legacy_event, template_sector, _legacy_venue_event = (
        seat_map_db
    )

    snapshot = EventSeatMapResponse.model_validate(
        get_event_seat_map(db, template_event.id)
    )

    assert snapshot.venue.coordinate_system == "normalized-top-left-v1"
    assert snapshot.venue.surfaces[0].name == "Floor"
    assert snapshot.sectors[0].geometry["shape"] == "polygon"
    assert snapshot.sectors[0].price_min_cents == 12_500
    assert snapshot.sectors[0].price_max_cents == 20_000
    assert snapshot.sectors[0].price_cents is None
    assert snapshot.sectors[0].rows[0].row == "AA"
    assert snapshot.sectors[0].rows[0].geometry["shape"] == "polyline"
    assert snapshot.sectors[0].rows[0].seats[0].geometry["position"] == {
        "x": 0.2,
        "y": 0.3,
    }
    assert snapshot.sectors[0].rows[0].seats[0].price_cents == 12_500
    assert snapshot.sectors[0].rows[0].seats[0].status == "BLOCKED"
    assert {
        seat.status
        for row in snapshot.sectors[0].rows
        for seat in row.seats
    } == {"FREE", "SOLD", "BLOCKED"}
    no_geometry_row_response = next(
        row for row in snapshot.sectors[0].rows if row.row == "BB"
    )
    assert no_geometry_row_response.geometry == {}
    assert no_geometry_row_response.seats[0].geometry == {}
    assert no_geometry_row_response.seats[0].price_cents == 20_000
    sector_summary = SectorResponse.model_validate(
        get_sectors_by_event(db, template_event.id)[0]
    )
    assert sector_summary.price_cents == 12_500
    assert sector_summary.price_min_cents == 12_500
    assert sector_summary.price_max_cents == 20_000

    admin_rows = get_event_seats_by_sector(
        db,
        template_event.id,
        template_sector.id,
    )
    assert admin_rows["rows"][0]["row"] == "AA"


def test_snapshot_supports_legacy_sector_rows_and_prices(seat_map_db):
    db, _template_event, legacy_event, _template_sector, _legacy_venue_event = (
        seat_map_db
    )

    snapshot = EventSeatMapResponse.model_validate(
        get_event_seat_map(db, legacy_event.id)
    )

    assert snapshot.venue is None
    assert snapshot.sectors[0].price_min_cents == 7_500
    assert snapshot.sectors[0].price_max_cents == 7_500
    assert snapshot.sectors[0].rows[0].row == "A"
    assert snapshot.sectors[0].rows[0].seats[0].price_cents == 7_500


def test_snapshot_returns_none_for_unknown_event(seat_map_db):
    db, _template_event, _legacy_event, _template_sector, _legacy_venue_event = (
        seat_map_db
    )

    assert get_event_seat_map(db, 999_999) is None


def test_snapshot_supports_legacy_venue_rows(seat_map_db):
    db, _template_event, _legacy_event, _template_sector, legacy_venue_event = (
        seat_map_db
    )

    snapshot = EventSeatMapResponse.model_validate(
        get_event_seat_map(db, legacy_venue_event.id)
    )

    assert snapshot.venue.coordinate_system == "legacy-canvas-v1"
    assert snapshot.sectors[0].rows[0].row == "B"
    assert snapshot.sectors[0].rows[0].seats[0].geometry["angle"] == 0.1
    assert snapshot.sectors[0].rows[0].seats[0].price_cents == 9_500


def test_seat_map_endpoint_returns_snapshot_schema(seat_map_db):
    db, template_event, _legacy_event, _template_sector, _legacy_venue_event = (
        seat_map_db
    )
    app = FastAPI()
    app.include_router(seats_router.router)
    app.dependency_overrides[get_db] = lambda: db

    with TestClient(app) as client:
        response = client.get(f"/seats/event/{template_event.id}/map")

    assert response.status_code == 200
    assert response.json()["event_id"] == template_event.id
    assert response.json()["venue"]["coordinate_system"] == "normalized-top-left-v1"
    assert response.json()["sectors"][0]["price_min_cents"] == 12_500
    assert response.json()["sectors"][0]["price_max_cents"] == 20_000
