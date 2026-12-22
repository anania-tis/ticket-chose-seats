from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.modules.orders.models import Order

from app.modules.events.models import Event
from app.modules.events.schemas import EventCreate, EventUpdate
from app.modules.events.templates import EVENT_TEMPLATES
from app.modules.venues.models import EventSeat, Venue, VenueSeat, VenueSector


VENUE_KEY_BY_TEMPLATE = {
    "basketball-arena": "basketball-arena-fedexforum",
}


def _venue_for_template(db: Session, template_key: str):
    venue_key = VENUE_KEY_BY_TEMPLATE.get(template_key, template_key)
    return db.scalar(select(Venue).where(Venue.key == venue_key))


def _event_response(db: Session, event: Event) -> dict:
    venue = db.get(Venue, event.venue_id) if event.venue_id is not None else None
    return {
        "id": event.id,
        "name": event.name,
        "venue": event.venue,
        "description": event.description,
        "starts_at": event.starts_at,
        "image_url": event.image_url,
        "template_key": event.template_key,
        "venue_id": event.venue_id,
        "template_category": venue.category if venue else None,
        "map_type": venue.map_type if venue else None,
    }


def get_event_templates(db: Session) -> list[dict]:
    templates = [template.copy() for template in EVENT_TEMPLATES]
    venue_rows = db.scalars(select(Venue).order_by(Venue.name, Venue.id)).all()
    venue_by_key = {venue.key: venue for venue in venue_rows}

    for template in templates:
        venue_key = VENUE_KEY_BY_TEMPLATE.get(template["key"])
        venue = venue_by_key.get(venue_key) if venue_key else None
        if venue:
            template.update({
                "name": venue.name,
                "description": venue.description or template["description"],
                "category": venue.category,
                "map_type": venue.map_type,
            })

    represented_keys = set(VENUE_KEY_BY_TEMPLATE.values())
    template_by_key = {template["key"]: template for template in templates}
    for venue in venue_rows:
        if venue.key in represented_keys:
            continue
        dynamic_template = {
            "key": venue.key,
            "name": venue.name,
            "category": venue.category,
            "description": venue.description or "Template de recinto configurado pelo administrador.",
            "map_type": venue.map_type,
        }
        template_by_key[venue.key] = dynamic_template

    return list(template_by_key.values())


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

    return [_event_response(db, event) for event in result]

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

    return _event_response(db, new_event)


def get_event_by_id(db: Session, event_id: int):
    statement = select(Event).where(Event.id == event_id)

    result = db.scalars(statement).first()

    return _event_response(db, result) if result else None

def update_event(db: Session, event_id: int, event_data: EventUpdate):
    event = db.get(Event, event_id)

    if event is None:
        return None

    venue = _venue_for_template(db, event_data.template_key)
    next_venue_id = venue.id if venue else None
    if event.venue_id != next_venue_id:
        has_orders = db.scalar(
            select(Order.id).where(Order.event_id == event_id).limit(1)
        )
        if has_orders is not None:
            db.rollback()
            return False
        db.query(EventSeat).filter(EventSeat.event_id == event_id).delete(synchronize_session=False)

    event.name = event_data.name
    event.venue = event_data.venue
    event.description = event_data.description
    event.starts_at = event_data.starts_at
    event.image_url = event_data.image_url
    event.template_key = event_data.template_key
    event.venue_id = next_venue_id

    db.commit()
    db.refresh(event)

    _seed_event_seats(db, event, venue)
    db.commit()

    return _event_response(db, event)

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
