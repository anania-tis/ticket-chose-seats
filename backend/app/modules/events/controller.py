from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.orders.models import Order

from app.modules.events.models import Event
from app.modules.events.schemas import EventCreate, EventUpdate
from app.modules.events.templates import EVENT_TEMPLATES
from app.modules.venues.models import (
    EventSeat,
    Venue,
    VenueSeat,
    VenueSector,
    VenueTemplate,
    VenueTemplateVersion,
)
from app.modules.venues.template_versioning import TemplateVersionStatus


VENUE_KEY_BY_TEMPLATE = {
    "basketball-arena": "basketball-arena-fedexforum",
}


class EventTemplateVersionError(ValueError):
    pass


class EventTemplateVersionNotFoundError(EventTemplateVersionError):
    pass


class EventTemplateVenueError(EventTemplateVersionError):
    pass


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
        "template_version_id": event.template_version_id,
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


def _resolve_event_template_version(
    db: Session,
    template_key: str,
    venue: Venue | None,
    requested_version_id: int | None = None,
) -> VenueTemplateVersion | None:
    if requested_version_id is None:
        template = db.scalar(
            select(VenueTemplate)
            .where(VenueTemplate.key == template_key)
            .with_for_update()
        )
        if template is None:
            return None

        version = db.scalar(
            select(VenueTemplateVersion)
            .where(
                VenueTemplateVersion.template_id == template.id,
                VenueTemplateVersion.status == TemplateVersionStatus.PUBLISHED.value,
            )
            .order_by(VenueTemplateVersion.version_number.desc())
            .limit(1)
            .with_for_update()
        )
        if version is None:
            raise EventTemplateVersionError(
                "O template seleccionado ainda não tem uma versão publicada."
            )
    else:
        version = db.scalar(
            select(VenueTemplateVersion)
            .where(VenueTemplateVersion.id == requested_version_id)
            .with_for_update()
        )
        if version is None:
            raise EventTemplateVersionNotFoundError(
                "A versão do template não foi encontrada."
            )
        if version.status != TemplateVersionStatus.PUBLISHED.value:
            raise EventTemplateVersionError(
                "Só é possível associar versões PUBLISHED a eventos."
            )
        template = db.get(VenueTemplate, version.template_id)
        if template is None:
            raise EventTemplateVersionError(
                "A versão não está associada a uma identidade de template."
            )

    if template.key != template_key:
        raise EventTemplateVersionError(
            "A versão seleccionada pertence a outro template."
        )
    if venue is None:
        raise EventTemplateVenueError(
            "A versão publicada ainda não está ligada a um Venue operacional."
        )
    return version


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
    try:
        venue = _venue_for_template(db, event_data.template_key)
        version = _resolve_event_template_version(
            db,
            event_data.template_key,
            venue,
            event_data.template_version_id,
        )
        new_event = Event(
            name=event_data.name,
            venue=event_data.venue,
            description=event_data.description,
            starts_at=event_data.starts_at,
            image_url=event_data.image_url,
            template_key=event_data.template_key,
            template_version_id=version.id if version else None,
            venue_id=venue.id if venue else None,
        )

        db.add(new_event)
        db.flush()
        _seed_event_seats(db, new_event, venue)
        db.commit()
        db.refresh(new_event)
        return _event_response(db, new_event)
    except Exception:
        db.rollback()
        raise


def get_event_by_id(db: Session, event_id: int):
    statement = select(Event).where(Event.id == event_id)

    result = db.scalars(statement).first()

    return _event_response(db, result) if result else None

def update_event(db: Session, event_id: int, event_data: EventUpdate):
    event = db.scalar(
        select(Event)
        .where(Event.id == event_id)
        .with_for_update()
    )

    if event is None:
        return None

    try:
        venue = _venue_for_template(db, event_data.template_key)
        template_key_changed = event.template_key != event_data.template_key
        version_id_was_supplied = (
            "template_version_id" in event_data.model_fields_set
        )
        requested_version_id = event_data.template_version_id

        if requested_version_id is not None:
            if (
                requested_version_id == event.template_version_id
                and not template_key_changed
            ):
                next_template_version_id = event.template_version_id
            else:
                version = _resolve_event_template_version(
                    db,
                    event_data.template_key,
                    venue,
                    requested_version_id,
                )
                next_template_version_id = version.id if version else None
        elif template_key_changed:
            version = _resolve_event_template_version(
                db,
                event_data.template_key,
                venue,
            )
            next_template_version_id = version.id if version else None
        elif version_id_was_supplied:
            next_template_version_id = None
        else:
            next_template_version_id = event.template_version_id

        next_venue_id = venue.id if venue else None
        version_changed = next_template_version_id != event.template_version_id
        venue_changed = event.venue_id != next_venue_id

        if version_changed:
            has_event_seats = db.scalar(
                select(EventSeat.id)
                .where(EventSeat.event_id == event_id)
                .limit(1)
            )
            has_orders = db.scalar(
                select(Order.id)
                .where(Order.event_id == event_id)
                .limit(1)
            )
            if has_event_seats is not None or has_orders is not None:
                db.rollback()
                return False

        if venue_changed:
            has_orders = db.scalar(
                select(Order.id).where(Order.event_id == event_id).limit(1)
            )
            if has_orders is not None:
                db.rollback()
                return False
            db.query(EventSeat).filter(
                EventSeat.event_id == event_id
            ).delete(synchronize_session=False)

        event.name = event_data.name
        event.venue = event_data.venue
        event.description = event_data.description
        event.starts_at = event_data.starts_at
        event.image_url = event_data.image_url
        event.template_key = event_data.template_key
        event.template_version_id = next_template_version_id
        event.venue_id = next_venue_id

        db.flush()
        _seed_event_seats(db, event, venue)
        db.commit()
        db.refresh(event)
        return _event_response(db, event)
    except Exception:
        db.rollback()
        raise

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
