from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat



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

        db.commit()
        db.refresh(seat)

        return seat

    except Exception:
        db.rollback()
        raise
