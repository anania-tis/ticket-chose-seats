from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy import select
from app.modules.orders.models import Order

from app.modules.events.models import Event
from app.modules.events.schemas import EventCreate, EventUpdate

def get_events(db: Session):
    statement = select(Event)
    result = db.scalars(statement).all()

    return result

def create_event(db: Session, event_data: EventCreate):
    new_event = Event(
        name=event_data.name,
        venue=event_data.venue,
        description=event_data.description,
        starts_at=event_data.starts_at,
        image_url=event_data.image_url,
        template_key=event_data.template_key
    )

    db.add(new_event)
    db.commit()
    db.refresh(new_event)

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

    db.commit()
    db.refresh(event)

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
