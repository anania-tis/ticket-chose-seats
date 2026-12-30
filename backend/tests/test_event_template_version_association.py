from datetime import datetime, timedelta, timezone
import uuid

import pytest
from sqlalchemy import BigInteger, create_engine, event as sqlalchemy_event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session

from app.database.base import Base
from app.modules.admins.models import Admin
from app.modules.events import controller as event_controller
from app.modules.events.models import Event
from app.modules.events.schemas import EventCreate, EventUpdate
from app.modules.orders.models import Order
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.tickets.models import Ticket
from app.modules.venues.models import (
    EventSeat,
    Venue,
    VenueSeat,
    VenueSector,
    VenueTemplate,
    VenueTemplateVersion,
)
from app.modules.venues.template_versioning import (
    TemplateVersionStateError,
    TemplateVersionStatus,
    create_template_identity,
    create_template_version,
    delete_template_version,
    publish_template_version,
    retire_template_version,
    validate_template_version,
)


@compiles(BigInteger, "sqlite")
def _compile_bigint_as_integer(_type, _compiler, **_kwargs):
    return "INTEGER"


def valid_document(key: str) -> dict:
    return {
        "schema_version": "1.0",
        "metadata": {
            "key": key,
            "name": "Test Arena",
            "category": "sports",
            "sport": "basketball",
        },
        "canvas_width": 1200,
        "canvas_height": 900,
        "surfaces": [
            {
                "id": "court",
                "name": "Court",
                "order": 0,
                "geometry": {
                    "shape": "rectangle",
                    "center": {"x": 0.5, "y": 0.5},
                    "width": 0.3,
                    "height": 0.2,
                },
            }
        ],
        "sectors": [
            {
                "id": "sector-east",
                "code": "E",
                "name": "East",
                "order": 0,
                "surface_id": "court",
                "geometry": {
                    "shape": "polygon",
                    "points": [
                        {"x": 0.65, "y": 0.3},
                        {"x": 0.95, "y": 0.3},
                        {"x": 0.95, "y": 0.7},
                    ],
                },
                "rows": [
                    {
                        "id": "east-row-a",
                        "label": "A",
                        "order": 0,
                        "geometry": {
                            "shape": "polyline",
                            "points": [
                                {"x": 0.7, "y": 0.4},
                                {"x": 0.9, "y": 0.4},
                            ],
                        },
                        "seats": [
                            {
                                "id": "east-a-1",
                                "number": 1,
                                "order": 0,
                                "position": {"x": 0.75, "y": 0.4},
                                "orientation_deg": 90,
                            }
                        ],
                    }
                ],
            }
        ],
    }


@pytest.fixture
def event_version_db():
    engine = create_engine("sqlite://")

    @sqlalchemy_event.listens_for(engine, "connect")
    def _enable_sqlite_foreign_keys(connection, _record):
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    db = Session(engine, expire_on_commit=False)
    venue = Venue(
        key="versioned-arena-template",
        name="Versioned Arena",
        category="basketball",
        map_type="basketball-arena",
        canvas_width=1200,
        canvas_height=900,
        court_geometry={},
    )
    db.add(venue)
    db.flush()
    sector = VenueSector(
        venue_id=venue.id,
        code="E01",
        name="East",
        tier="lower",
        sort_order=1,
        default_price_cents=2500,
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

    yield db, venue, seat

    db.close()
    engine.dispose()


def create_published_version(
    db: Session,
    key: str = "versioned-arena-template",
) -> VenueTemplateVersion:
    template = db.scalar(select(VenueTemplate).where(VenueTemplate.key == key))
    if template is None:
        template = create_template_identity(db, key)
    version_number = (
        db.scalar(
            select(VenueTemplateVersion.version_number)
            .where(VenueTemplateVersion.template_id == template.id)
            .order_by(VenueTemplateVersion.version_number.desc())
            .limit(1)
        )
        or 0
    ) + 1
    version = create_template_version(
        db,
        template.id,
        version_number,
        "1.0",
        valid_document(key),
    )
    validate_template_version(db, version.id)
    return publish_template_version(db, version.id)


def create_event_data(
    template_version_id: int | None = None,
    template_key: str = "versioned-arena-template",
) -> EventCreate:
    return EventCreate(
        name="Versioned test event",
        venue="Versioned Arena",
        starts_at=datetime.now(timezone.utc) + timedelta(days=30),
        template_key=template_key,
        template_version_id=template_version_id,
    )


def event_update_data(event: Event, template_version_id: int | None) -> EventUpdate:
    return EventUpdate(
        name=event.name,
        venue=event.venue,
        description=event.description,
        starts_at=(
            event.starts_at
            if event.starts_at.tzinfo is not None
            else event.starts_at.replace(tzinfo=timezone.utc)
        ),
        image_url=event.image_url,
        template_key=event.template_key,
        template_version_id=template_version_id,
    )


def test_new_events_pin_latest_or_explicit_published_version(event_version_db):
    db, _venue, _seat = event_version_db
    first = create_published_version(db)

    first_event = event_controller.create_event(db, create_event_data())
    second = create_published_version(db)
    latest_event = event_controller.create_event(db, create_event_data())
    pinned_event = event_controller.create_event(
        db,
        create_event_data(template_version_id=first.id),
    )

    assert first_event["template_version_id"] == first.id
    assert latest_event["template_version_id"] == second.id
    assert pinned_event["template_version_id"] == first.id
    assert db.get(Event, first_event["id"]).template_version_id == first.id


@pytest.mark.parametrize(
    "state",
    [
        TemplateVersionStatus.DRAFT.value,
        TemplateVersionStatus.VALIDATED.value,
        TemplateVersionStatus.RETIRED.value,
    ],
)
def test_event_rejects_non_published_versions(event_version_db, state):
    db, _venue, _seat = event_version_db
    template = create_template_identity(db, "versioned-arena-template")
    version = create_template_version(
        db,
        template.id,
        1,
        "1.0",
        valid_document(template.key),
    )
    if state in {
        TemplateVersionStatus.VALIDATED.value,
        TemplateVersionStatus.RETIRED.value,
    }:
        validate_template_version(db, version.id)
    if state == TemplateVersionStatus.RETIRED.value:
        publish_template_version(db, version.id)
        retire_template_version(db, version.id)

    with pytest.raises(event_controller.EventTemplateVersionError):
        event_controller.create_event(
            db,
            create_event_data(template_version_id=version.id),
        )

    assert db.scalar(select(Event.id)) is None


def test_event_rejects_a_version_owned_by_another_template(event_version_db):
    db, _venue, _seat = event_version_db
    version = create_published_version(db, "other-arena-template")

    with pytest.raises(event_controller.EventTemplateVersionError):
        event_controller.create_event(
            db,
            create_event_data(template_version_id=version.id),
        )

    assert db.scalar(select(Event.id)) is None


def test_event_rejects_a_versioned_template_without_a_legacy_venue(event_version_db):
    db, _venue, _seat = event_version_db
    version = create_published_version(db, "unmapped-arena-template")

    with pytest.raises(event_controller.EventTemplateVenueError):
        event_controller.create_event(
            db,
            create_event_data(
                template_version_id=version.id,
                template_key="unmapped-arena-template",
            ),
        )

    assert db.scalar(select(Event.id)) is None


def test_draft_identity_without_publication_cannot_fall_back_to_legacy(event_version_db):
    db, _venue, _seat = event_version_db
    template = create_template_identity(db, "versioned-arena-template")
    create_template_version(
        db,
        template.id,
        1,
        "1.0",
        valid_document(template.key),
    )

    with pytest.raises(event_controller.EventTemplateVersionError):
        event_controller.create_event(db, create_event_data())

    assert db.scalar(select(Event.id)) is None


def test_version_cannot_change_after_event_seats_exist_and_ids_are_preserved(
    event_version_db,
):
    db, _venue, _seat = event_version_db
    first = create_published_version(db)
    event_result = event_controller.create_event(db, create_event_data())
    second = create_published_version(db)
    event_seat_id = db.scalar(
        select(EventSeat.id).where(EventSeat.event_id == event_result["id"])
    )
    order = Order(
        code="ORD-EVENT-VERSION",
        event_id=event_result["id"],
        buyer_name="Test Buyer",
        buyer_email="buyer@example.test",
        total_cents=2500,
        status="PAID",
    )
    db.add(order)
    db.flush()
    ticket = Ticket(
        code=str(uuid.uuid4()).upper(),
        order_id=order.id,
        event_seat_id=event_seat_id,
        price_cents=2500,
    )
    db.add(ticket)
    db.commit()
    ticket_id = ticket.id

    result = event_controller.update_event(
        db,
        event_result["id"],
        event_update_data(db.get(Event, event_result["id"]), second.id),
    )

    assert result is False
    assert db.get(Event, event_result["id"]).template_version_id == first.id
    assert db.scalar(
        select(EventSeat.id).where(EventSeat.event_id == event_result["id"])
    ) == event_seat_id
    assert db.get(Ticket, ticket_id) is not None


def test_version_cannot_change_when_an_order_exists(event_version_db):
    db, _venue, seat = event_version_db
    first = create_published_version(db)
    db.delete(seat)
    db.commit()
    event_result = event_controller.create_event(db, create_event_data())
    second = create_published_version(db)
    order = Order(
        code="ORD-VERSION-LOCK",
        event_id=event_result["id"],
        buyer_name="Test Buyer",
        buyer_email="buyer@example.test",
        total_cents=0,
        status="PAID",
    )
    db.add(order)
    db.commit()

    result = event_controller.update_event(
        db,
        event_result["id"],
        event_update_data(db.get(Event, event_result["id"]), second.id),
    )

    assert result is False
    assert db.get(Event, event_result["id"]).template_version_id == first.id
    assert db.get(Order, order.id) is not None
    assert db.scalar(
        select(EventSeat.id).where(EventSeat.event_id == event_result["id"])
    ) is None


def test_event_without_matching_version_remains_legacy_and_unassociated(
    event_version_db,
):
    db, _venue, _seat = event_version_db
    event = Event(
        name="Legacy event",
        venue="Legacy venue",
        starts_at=datetime.now(timezone.utc) + timedelta(days=30),
        template_key="classic-seating",
    )
    db.add(event)
    db.commit()
    db.refresh(event)

    assert event.template_version_id is None


def test_associated_version_cannot_be_deleted_by_service_or_database(
    event_version_db,
):
    db, _venue, _seat = event_version_db
    version = create_published_version(db)
    event_result = event_controller.create_event(db, create_event_data())

    with pytest.raises(TemplateVersionStateError):
        delete_template_version(db, version.id)

    db.delete(db.get(VenueTemplateVersion, version.id))
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()

    event = db.get(Event, event_result["id"])
    assert event.template_version_id == version.id
    assert db.get(VenueTemplateVersion, version.id) is not None
