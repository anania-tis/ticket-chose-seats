
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.sectors.schemas import SectorCreate
from app.modules.venues.models import EventSeat, VenueSeat, VenueSector


def create_sector_with_seats(db: Session, sector_data: SectorCreate):
    event = db.get(Event, sector_data.event_id)

    if event is None:
        return None

    sector = Sector(
        event_id=sector_data.event_id,
        name=sector_data.name,
        price_cents=sector_data.price_cents
    )

    try:
        db.add(sector)
        db.flush()

        seats = [
            Seat(
                sector_id=sector.id,
                row=row,
                number=number
            )
            for row in sector_data.rows
            for number in range(1, sector_data.seats_per_row + 1)
        ]

        db.add_all(seats)
        db.commit()
        db.refresh(sector)

        return sector

    except Exception:
        db.rollback()
        raise


def get_sectors_by_event(db: Session, event_id: int):
    event = db.get(Event, event_id)

    if event and event.venue_id:
        rows = db.execute(
            select(VenueSector)
            .where(VenueSector.venue_id == event.venue_id)
            .order_by(VenueSector.sort_order)
        ).scalars().all()
        prices = dict(db.execute(
            select(VenueSector.id, EventSeat.price_cents)
            .join(VenueSeat, VenueSeat.venue_sector_id == VenueSector.id)
            .join(EventSeat, EventSeat.venue_seat_id == VenueSeat.id)
            .where(EventSeat.event_id == event_id)
            .where(VenueSector.venue_id == event.venue_id)
            .distinct(VenueSector.id)
        ).all())
        return [
            {
                "id": sector.id,
                "event_id": event_id,
                "name": sector.name,
                "price_cents": prices.get(sector.id, sector.default_price_cents),
                "code": sector.code,
                "tier": sector.tier,
                "geometry": sector.geometry,
            }
            for sector in rows
        ]

    statement = (
        select(Sector)
        .where(Sector.event_id == event_id)
        .order_by(Sector.id)
    )

    return db.scalars(statement).all()
