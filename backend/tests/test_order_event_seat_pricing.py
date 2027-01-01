from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import BigInteger, create_engine, select
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.database.base import Base
from app.modules.admins.models import Admin
from app.modules.events.models import Event
from app.modules.orders.controller import create_order
from app.modules.orders.models import Order
from app.modules.orders.schemas import OrderCreate
from app.modules.tickets.models import Ticket
from app.modules.venues.models import (
    EventSeat,
    Venue,
    VenueRow,
    VenueSeat,
    VenueSector,
)


@compiles(BigInteger, "sqlite")
def _compile_bigint_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


@pytest.fixture
def pricing_db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)

    venue = Venue(
        key="pricing-test-venue",
        name="Pricing Test Venue",
        category="sports",
        map_type="basketball-arena",
        canvas_width=1200,
        canvas_height=900,
        court_geometry={},
    )
    db.add(venue)
    db.flush()
    event = Event(
        name="Pricing Test Event",
        venue=venue.name,
        starts_at=datetime.now(timezone.utc) + timedelta(days=1),
        template_key=venue.key,
        venue_id=venue.id,
    )
    sector = VenueSector(
        venue_id=venue.id,
        code="L01",
        name="Lower 01",
        tier="lower",
        sort_order=1,
        default_price_cents=120_000,
        geometry={},
    )
    db.add_all([event, sector])
    db.flush()
    row = VenueRow(
        venue_sector_id=sector.id,
        source_template_row_id="lower-a",
        label="AA",
        sort_order=0,
        geometry={},
    )
    db.add(row)
    db.flush()
    seat = VenueSeat(
        venue_sector_id=sector.id,
        venue_row_id=row.id,
        source_template_seat_id="lower-a-1",
        sort_order=0,
        row=None,
        number=1,
        geometry={},
    )
    db.add(seat)
    db.flush()
    event_seat = EventSeat(
        event_id=event.id,
        venue_seat_id=seat.id,
        price_cents=85_000,
        status="FREE",
    )
    db.add(event_seat)
    db.commit()

    yield db, event, event_seat

    db.close()
    engine.dispose()


def test_order_and_ticket_use_event_seat_price_snapshot(pricing_db):
    db, event, event_seat = pricing_db
    order_data = OrderCreate(
        event_id=event.id,
        seat_ids=[event_seat.id],
        buyer_name="Test Buyer",
        buyer_email="buyer@example.com",
    )

    result = create_order(db, order_data)

    saved_order = db.scalar(select(Order).where(Order.event_id == event.id))
    ticket = db.scalar(
        select(Ticket).where(Ticket.event_seat_id == event_seat.id)
    )

    assert result["order"].total_cents == 85_000
    assert saved_order.total_cents == 85_000
    assert ticket.price_cents == 85_000
    assert event_seat.status == "SOLD"
    assert result["tickets"][0]["row"] == "AA"
