from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.modules.orders.models import Order

from app.modules.events.models import Event
from app.modules.events.schemas import EventCreate, EventUpdate
from app.modules.venues.models import EventSeat, Venue, VenueSeat, VenueSector


VENUE_KEY_BY_TEMPLATE = {
    "basketball-arena": "basketball-arena-fedexforum",
}


def _venue_for_template(db: Session, template_key: str):
    venue_key = VENUE_KEY_BY_TEMPLATE.get(template_key)
    if venue_key is None:
        return None
    return db.scalar(select(Venue).where(Venue.key == venue_key))


def _seed_event_seats(db: Session, event: Event, venue: Venue | None):
    if venue is None:
        return
    rows = db.execute(
        select(VenueSeat.id, VenueSector.default_price_cents)
        .join(VenueSector, VenueSeat.venue_sector_id == VenueSector.id)
        .where(VenueSector.venue_id == venue.id)
    ).all()
    existing_ids = set(db.scalars(
        select(EventSeat.venue_seat_id).where(EventSeat.event_id == event.id)
    ).all())
    db.add_all(
        EventSeat(
            event_id=event.id,
            venue_seat_id=venue_seat_id,
            price_cents=price_cents,
            status="FREE"
        )
        for venue_seat_id, price_cents in rows
        if venue_seat_id not in existing_ids
    )

def get_events(db: Session):
    statement = select(Event)
    result = db.scalars(statement).all()

    return result

def create_event(db: Session, event_data: EventCreate):
    venue = _venue_for_template(db, event_data.template_key)
    new_event = Event(
        name=event_data.name,
        venue=event_data.venue,
        description=event_data.description,
        starts_at=event_data.starts_at,
        image_url=event_data.image_url,
        template_key=event_data.template_key,
        venue_id=venue.id if venue else None
    )

    db.add(new_event)
    db.commit()
    db.refresh(new_event)

    _seed_event_seats(db, new_event, venue)
    db.commit()

    return new_event


def get_event_by_id(db: Session, event_id: int):
    statement = select(Event).where(Event.id == event_id)

    result = db.scalars(statement).first()

    return result

def update_event(db: Session, event_id: int, event_data: EventUpdate):
    event = db.get(Event, event_id)

    if event is None:
        return None

    event.name = event_data.name
    event.venue = event_data.venue
    event.description = event_data.description
    event.starts_at = event_data.starts_at
    event.image_url = event_data.image_url
    event.template_key = event_data.template_key
    venue = _venue_for_template(db, event_data.template_key)
    event.venue_id = venue.id if venue else None

    db.commit()
    db.refresh(event)

    _seed_event_seats(db, event, venue)
    db.commit()

    return event

def delete_event(db: Session, event_id: int):
    event = db.get(Event, event_id)

    if event is None:
        return None

    order_exists = db.scalar(
        select(Order.id)
        .where(Order.event_id == event_id)
        .limit(1)
    )

    if order_exists is not None:
        return False

    db.delete(event)
    db.commit()

    return event
