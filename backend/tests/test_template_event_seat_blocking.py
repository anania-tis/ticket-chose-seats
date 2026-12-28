from datetime import datetime, timezone

import pytest
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.database.base import Base
from app.modules.events.models import Event
from app.modules.events.controller import create_event, get_event_templates
from app.modules.events.schemas import EventCreate
from app.modules.outbox.models import OutboxEvent
from app.modules.seats.controller import (
    block_event_seat,
    get_event_seats_by_sector,
    unblock_event_seat,
)
from app.modules.venues.models import EventSeat, Venue, VenueSeat, VenueSector
from app.modules.venues.controller import create_template, get_templates, update_template
from app.modules.venues.schemas import VenueTemplateCreate


@compiles(BigInteger, "sqlite")
def _compile_bigint_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


@pytest.fixture
def template_seat_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)

    venue = Venue(
        key="test-basketball-arena",
        name="Test Arena",
        category="basketball",
        description="Venue for seat-blocking regression tests",
        map_type="basketball-arena",
        canvas_width=1200,
        canvas_height=900,
        court_geometry={},
    )
    db.add(venue)
    db.flush()

    events = [
        Event(
            name=f"Test event {index}",
            venue="Test Arena",
            starts_at=datetime.now(timezone.utc),
            template_key="basketball-arena",
            venue_id=venue.id,
        )
        for index in (1, 2)
    ]
    sector = VenueSector(
        venue_id=venue.id,
        code="L01",
        name="Lower 01",
        tier="lower",
        sort_order=1,
        default_price_cents=85000,
        geometry={},
    )
    db.add_all([*events, sector])
    db.flush()

    venue_seat = VenueSeat(
        venue_sector_id=sector.id,
        row="A",
        number=1,
        geometry={},
    )
    db.add(venue_seat)
    db.flush()

    event_seats = [
        EventSeat(
            event_id=event.id,
            venue_seat_id=venue_seat.id,
            price_cents=85000,
            status="FREE",
        )
        for event in events
    ]
    db.add_all(event_seats)
    db.commit()

    yield db, events, sector.id, event_seats

    db.close()
    engine.dispose()


def test_template_seat_can_be_blocked_and_unblocked_per_event(template_seat_db):
    db, events, sector_id, event_seats = template_seat_db
    first_event, second_event = events
    first_seat, second_seat = event_seats

    blocked = block_event_seat(db, first_event.id, first_seat.id)

    assert blocked.status == "BLOCKED"
    first_map = get_event_seats_by_sector(db, first_event.id, sector_id)
    second_map = get_event_seats_by_sector(db, second_event.id, sector_id)
    assert first_map["rows"][0]["seats"][0]["status"] == "BLOCKED"
    assert second_map["rows"][0]["seats"][0]["status"] == "FREE"

    outbox_events = db.scalars(select(OutboxEvent).order_by(OutboxEvent.id)).all()
    assert len(outbox_events) == 1
    assert outbox_events[0].event_id == first_event.id
    assert outbox_events[0].payload["seat_ids"] == [first_seat.id]
    assert outbox_events[0].payload["idempotency_key"] == outbox_events[0].idempotency_key
    assert outbox_events[0].failed_at is None

    unblocked = unblock_event_seat(db, first_event.id, first_seat.id)

    assert unblocked.status == "FREE"
    assert get_event_seats_by_sector(db, first_event.id, sector_id)["rows"][0]["seats"][0]["status"] == "FREE"
    assert db.query(OutboxEvent).count() == 2


def test_template_seat_blocking_rejects_sold_and_wrong_event_seats(template_seat_db):
    db, events, _sector_id, event_seats = template_seat_db
    first_event, second_event = events
    first_seat, _second_seat = event_seats

    assert block_event_seat(db, second_event.id, first_seat.id) is None

    first_seat.status = "SOLD"
    db.commit()

    assert block_event_seat(db, first_event.id, first_seat.id) is False
    assert unblock_event_seat(db, first_event.id, first_seat.id) is False
    assert db.query(OutboxEvent).count() == 0


def test_admin_template_configuration_creates_event_ready_sectors_and_prices(template_seat_db):
    db, _events, _sector_id, _event_seats = template_seat_db
    template_data = VenueTemplateCreate(
        key="arena-configurada",
        name="Arena Configurada",
        category="basketball",
        description="Template criado pelo painel",
        map_type="basketball-arena",
        sector_groups=[
            {
                "code_prefix": "L",
                "name_prefix": "Anel inferior",
                "tier": "lower",
                "count": 2,
                "row_count": 3,
                "seats_per_row": 4,
                "price_cents": 99000,
            },
            {
                "code_prefix": "V",
                "name_prefix": "VIP",
                "tier": "vip",
                "count": 1,
                "row_count": 2,
                "seats_per_row": 3,
                "price_cents": 175000,
            },
        ],
    )

    venue = create_template(db, template_data)
    template_summary = next(item for item in get_templates(db) if item["id"] == venue.id)
    event_templates = get_event_templates(db)
    event = create_event(db, EventCreate(
        name="Jogo na Arena Configurada",
        venue="Arena Configurada",
        starts_at=datetime.now(timezone.utc),
        template_key=venue.key,
    ))

    assert template_summary["sector_count"] == 3
    assert template_summary["capacity"] == 30
    assert [sector["price_cents"] for sector in template_summary["sectors"]] == [99000, 99000, 175000]
    assert any(item["key"] == "arena-configurada" for item in event_templates)
    assert event["venue_id"] == venue.id
    assert db.query(EventSeat).filter(EventSeat.event_id == event["id"]).count() == 30
    assert db.query(EventSeat).filter(
        EventSeat.event_id == event["id"],
        EventSeat.price_cents == 175000,
    ).count() == 6

    updated_template = VenueTemplateCreate(
        key="arena-configurada",
        name="Arena Configurada Renovada",
        category="basketball",
        description="Preços padrão revistos",
        map_type="basketball-arena",
        sector_groups=[
            {
                "code_prefix": "L",
                "name_prefix": "Anel inferior",
                "tier": "lower",
                "count": 2,
                "row_count": 3,
                "seats_per_row": 4,
                "price_cents": 110000,
            },
            {
                "code_prefix": "V",
                "name_prefix": "VIP",
                "tier": "vip",
                "count": 1,
                "row_count": 2,
                "seats_per_row": 3,
                "price_cents": 190000,
            },
        ],
    )
    assert update_template(db, venue.id, updated_template).name == "Arena Configurada Renovada"
    revised_summary = next(item for item in get_templates(db) if item["id"] == venue.id)
    assert [sector["price_cents"] for sector in revised_summary["sectors"]] == [110000, 110000, 190000]
    assert db.query(EventSeat).filter(
        EventSeat.event_id == event["id"],
        EventSeat.price_cents == 99000,
    ).count() == 24

    changed_structure = VenueTemplateCreate(
        key="arena-configurada",
        name="Arena Configurada Renovada",
        category="basketball",
        map_type="basketball-arena",
        sector_groups=[
            {
                "code_prefix": "L",
                "name_prefix": "Anel inferior",
                "tier": "lower",
                "count": 2,
                "row_count": 3,
                "seats_per_row": 5,
                "price_cents": 110000,
            },
        ],
    )
    assert update_template(db, venue.id, changed_structure) is False
