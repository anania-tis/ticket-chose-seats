
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.sectors.schemas import SectorCreate
from app.modules.templates.service import detect_event_category


def create_sector_with_seats(db: Session, sector_data: SectorCreate):
    event = db.get(Event, sector_data.event_id)

    if event is None:
        return None

    if getattr(event, "category", None) is None:
        event.category = detect_event_category(event)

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
    statement = (
        select(Sector)
        .where(Sector.event_id == event_id)
        .order_by(Sector.id)
    )

    return db.scalars(statement).all()
