from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.venues.models import EventSeat, VenueSeat, VenueSector

from app.modules.outbox.service import record_seat_update


def get_seats_by_sector(db: Session, sector_id: int):

    sector = db.get(Sector, sector_id)

    if sector is None:
        return None

    statement = (
        select(
            Seat.id,
            Seat.row,
            Seat.number,
            Seat.status
        )
        .where(Seat.sector_id == sector_id)
        .order_by(Seat.row, Seat.number)
    )

    seats = db.execute(statement).all()

    rows = {}

    for seat in seats:
        if seat.row not in rows:
            rows[seat.row] = []

        rows[seat.row].append({
            "id": seat.id,
            "number": seat.number,
            "status": seat.status
        })



    return {
        "sector_id": sector_id,
        "rows": [
            {
                "row": row,
                "seats": row_seats
            }
            for row, row_seats in rows.items()
        ]
    }


def get_event_seats_by_sector(db: Session, event_id: int, sector_id: int):
    statement = (
        select(EventSeat, VenueSeat)
        .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
        .where(
            EventSeat.event_id == event_id,
            VenueSeat.venue_sector_id == sector_id
        )
        .order_by(VenueSeat.row, VenueSeat.number)
    )
    rows = {}
    for event_seat, venue_seat in db.execute(statement).all():
        rows.setdefault(venue_seat.row, []).append({
            "id": event_seat.id,
            "number": venue_seat.number,
            "status": event_seat.status,
        })
    return {
        "sector_id": sector_id,
        "rows": [
            {"row": row, "seats": seats}
            for row, seats in rows.items()
        ]
    }


def block_seat(db: Session, seat_id: int):
    try:
        statement = (
            select(Seat)
            .where(Seat.id == seat_id)
            .with_for_update()
        )

        seat = db.scalar(statement)

        if seat is None:
            db.rollback()
            return None

        if seat.status == "SOLD":
            db.rollback()
            return False

        seat.status = "BLOCKED"

        event_id = db.scalar(
            select(Sector.event_id).where(
                Sector.id == seat.sector_id
            )
        )

        record_seat_update(
            db,
            event_id=event_id,
            seat_ids=[seat.id]
        )

        db.commit()
        db.refresh(seat)

        return seat

    except Exception:
        db.rollback()
        raise

def unblock_seat(db: Session, seat_id: int):
    try:
        statement = (
            select(Seat)
            .where(Seat.id == seat_id)
            .with_for_update()
        )

        seat = db.scalar(statement)

        if seat is None:
            db.rollback()
            return None

        if seat.status != "BLOCKED":
            db.rollback()
            return False

        seat.status = "FREE"

        event_id = db.scalar(
            select(Sector.event_id).where(
                Sector.id == seat.sector_id
            )
        )

        record_seat_update(
            db,
            event_id=event_id,
            seat_ids=[seat.id]
        )

        db.commit()
        db.refresh(seat)

        return seat

    except Exception:
        db.rollback()
        raise


def block_event_seat(db: Session, event_id: int, event_seat_id: int):
    try:
        event_seat = db.scalar(
            select(EventSeat)
            .where(
                EventSeat.id == event_seat_id,
                EventSeat.event_id == event_id,
            )
            .with_for_update()
        )

        if event_seat is None:
            db.rollback()
            return None

        if event_seat.status == "SOLD":
            db.rollback()
            return False

        event_seat.status = "BLOCKED"
        record_seat_update(db, event_id=event_id, seat_ids=[event_seat.id])
        db.commit()
        db.refresh(event_seat)
        return event_seat

    except Exception:
        db.rollback()
        raise


def unblock_event_seat(db: Session, event_id: int, event_seat_id: int):
    try:
        event_seat = db.scalar(
            select(EventSeat)
            .where(
                EventSeat.id == event_seat_id,
                EventSeat.event_id == event_id,
            )
            .with_for_update()
        )

        if event_seat is None:
            db.rollback()
            return None

        if event_seat.status != "BLOCKED":
            db.rollback()
            return False

        event_seat.status = "FREE"
        record_seat_update(db, event_id=event_id, seat_ids=[event_seat.id])
        db.commit()
        db.refresh(event_seat)
        return event_seat

    except Exception:
        db.rollback()
        raise
