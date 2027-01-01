from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.venues.models import (
    EventSeat,
    Venue,
    VenueRow,
    VenueSeat,
    VenueSector,
    VenueSurface,
    VenueTemplateMaterialization,
)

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
        select(EventSeat, VenueSeat, VenueRow)
        .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
        .outerjoin(VenueRow, VenueSeat.venue_row_id == VenueRow.id)
        .where(
            EventSeat.event_id == event_id,
            VenueSeat.venue_sector_id == sector_id
        )
        .order_by(
            VenueRow.sort_order,
            VenueRow.id,
            VenueSeat.row,
            VenueSeat.number,
        )
    )
    rows = {}
    for event_seat, venue_seat, venue_row in db.execute(statement).all():
        row_label = venue_row.label if venue_row is not None else venue_seat.row
        if not row_label:
            raise ValueError(
                f"Venue seat {venue_seat.id} has no row label."
            )
        rows.setdefault(row_label, []).append({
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


def get_event_seat_map(db: Session, event_id: int):
    event = db.get(Event, event_id)
    if event is None:
        return None

    if event.venue_id is None:
        sectors = db.scalars(
            select(Sector)
            .where(Sector.event_id == event_id)
            .order_by(Sector.id)
        ).all()
        sector_data = {
            sector.id: {
                "id": sector.id,
                "event_id": event_id,
                "name": sector.name,
                "code": None,
                "tier": None,
                "sort_order": index,
                "surface_id": None,
                "geometry": None,
                "price_cents": sector.price_cents,
                "price_min_cents": sector.price_cents,
                "price_max_cents": sector.price_cents,
                "rows": [],
                "_rows": {},
            }
            for index, sector in enumerate(sectors)
        }
        seats = db.execute(
            select(Seat, Sector)
            .join(Sector, Seat.sector_id == Sector.id)
            .where(Sector.event_id == event_id)
            .order_by(Sector.id, Seat.row, Seat.number)
        ).all()

        for seat, sector in seats:
            row = sector_data[sector.id]["_rows"].setdefault(
                seat.row,
                {
                    "row": seat.row,
                    "sort_order": None,
                    "geometry": None,
                    "seats": [],
                },
            )
            row["seats"].append({
                "id": seat.id,
                "number": seat.number,
                "status": seat.status,
                "price_cents": sector.price_cents,
                "geometry": None,
            })

        return {
            "event_id": event_id,
            "venue": None,
            "sectors": [
                _finalize_seat_map_sector(sector)
                for sector in sector_data.values()
            ],
        }

    venue = db.get(Venue, event.venue_id)
    if venue is None:
        return None

    materialization = (
        db.get(VenueTemplateMaterialization, event.template_materialization_id)
        if event.template_materialization_id is not None
        else None
    )
    coordinate_system = (
        materialization.coordinate_system
        if materialization is not None
        else "legacy-canvas-v1"
    )
    surfaces = db.scalars(
        select(VenueSurface)
        .where(VenueSurface.venue_id == venue.id)
        .order_by(VenueSurface.sort_order, VenueSurface.id)
    ).all()
    sectors = db.scalars(
        select(VenueSector)
        .where(VenueSector.venue_id == venue.id)
        .order_by(VenueSector.sort_order, VenueSector.id)
    ).all()
    sector_data = {
        sector.id: {
            "id": sector.id,
            "event_id": event_id,
            "name": sector.name,
            "code": sector.code,
            "tier": sector.tier,
            "sort_order": sector.sort_order,
            "surface_id": sector.surface_id,
            "geometry": sector.geometry,
            "price_cents": sector.default_price_cents,
            "price_min_cents": None,
            "price_max_cents": None,
            "rows": [],
            "_rows": {},
            "_prices": [],
        }
        for sector in sectors
    }

    seat_rows = db.execute(
        select(
            EventSeat.id,
            EventSeat.status,
            EventSeat.price_cents,
            VenueSeat.number,
            VenueSeat.row,
            VenueSeat.geometry,
            VenueSector.id,
            VenueRow.id,
            VenueRow.label,
            VenueRow.sort_order,
            VenueRow.geometry,
        )
        .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
        .join(VenueSector, VenueSeat.venue_sector_id == VenueSector.id)
        .outerjoin(VenueRow, VenueSeat.venue_row_id == VenueRow.id)
        .where(
            EventSeat.event_id == event_id,
            VenueSector.venue_id == venue.id,
        )
    ).all()

    for (
        event_seat_id,
        event_seat_status,
        event_seat_price,
        seat_number,
        seat_row_label,
        seat_geometry,
        sector_id,
        venue_row_id,
        venue_row_label,
        venue_row_sort_order,
        venue_row_geometry,
    ) in seat_rows:
        row_label = venue_row_label if venue_row_id is not None else seat_row_label
        if not row_label:
            raise ValueError(f"Event seat {event_seat_id} has no row label.")

        sector_map = sector_data[sector_id]
        row_key = (
            ("template", venue_row_id)
            if venue_row_id is not None
            else ("legacy", row_label)
        )
        row = sector_map["_rows"].setdefault(
            row_key,
            {
                "row": row_label,
                "sort_order": (
                    venue_row_sort_order if venue_row_id is not None else None
                ),
                "geometry": (
                    venue_row_geometry if venue_row_id is not None else None
                ),
                "seats": [],
            },
        )
        row["seats"].append({
            "id": event_seat_id,
            "number": seat_number,
            "status": event_seat_status,
            "price_cents": event_seat_price,
            "geometry": seat_geometry,
        })
        sector_map["_prices"].append(event_seat_price)

    for sector_map in sector_data.values():
        prices = sector_map.pop("_prices")
        if prices:
            sector_map["price_min_cents"] = min(prices)
            sector_map["price_max_cents"] = max(prices)
            sector_map["price_cents"] = (
                prices[0]
                if sector_map["price_min_cents"] == sector_map["price_max_cents"]
                else None
            )
        else:
            sector_map["price_min_cents"] = sector_map["price_cents"]
            sector_map["price_max_cents"] = sector_map["price_cents"]

    return {
        "event_id": event_id,
        "venue": {
            "id": venue.id,
            "name": venue.name,
            "map_type": venue.map_type,
            "canvas_width": venue.canvas_width,
            "canvas_height": venue.canvas_height,
            "coordinate_system": coordinate_system,
            "court_geometry": venue.court_geometry,
            "surfaces": [
                {
                    "id": surface.id,
                    "name": surface.name,
                    "sort_order": surface.sort_order,
                    "geometry": surface.geometry,
                }
                for surface in surfaces
            ],
        },
        "sectors": [
            _finalize_seat_map_sector(sector_map)
            for sector_map in sector_data.values()
        ],
    }


def _finalize_seat_map_sector(sector: dict) -> dict:
    rows = sorted(
        sector.pop("_rows").values(),
        key=lambda row: (
            row["sort_order"] is None,
            row["sort_order"] if row["sort_order"] is not None else 0,
            row["row"],
        ),
    )
    for row in rows:
        row["seats"].sort(key=lambda seat: seat["number"])
    sector["rows"] = rows
    return sector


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
