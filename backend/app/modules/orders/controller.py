
import uuid
import base64

from datetime import datetime, timezone
from io import BytesIO

import qrcode

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.env import settings
from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.orders.models import Order
from app.modules.tickets.models import Ticket

from app.modules.outbox.service import record_seat_update
from app.modules.venues.models import (
    EventSeat,
    VenueRow,
    VenueSeat,
    VenueSector,
)

class OrderError(Exception):
    pass


class EventNotFoundError(OrderError):
    pass


class EventAlreadyStartedError(OrderError):
    pass


class OrderLimitExceededError(OrderError):
    pass


class SeatsUnavailableError(OrderError):
    pass


def generate_ticket_qr(ticket_code: str) -> str:
    qr = qrcode.make(ticket_code)

    buffer = BytesIO()
    qr.save(buffer, format="PNG")

    encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")

    return f"data:image/png;base64,{encoded}"


def get_ticket_details(db: Session, order_id: uuid.UUID):
    statement = (
        select(Ticket, Order, Event)
        .join(Order, Ticket.order_id == Order.id)
        .join(Event, Order.event_id == Event.id)
        .where(Ticket.order_id == order_id)
        .order_by(Ticket.created_at)
    )

    rows = db.execute(statement).all()
    result = []
    for ticket, order, event in rows:
        if ticket.event_seat_id:
            physical = db.execute(
                select(VenueSeat, VenueSector, VenueRow)
                .join(VenueSector, VenueSeat.venue_sector_id == VenueSector.id)
                .join(EventSeat, EventSeat.venue_seat_id == VenueSeat.id)
                .outerjoin(VenueRow, VenueSeat.venue_row_id == VenueRow.id)
                .where(EventSeat.id == ticket.event_seat_id)
            ).one()
            seat, sector, venue_row = physical
            row_label = venue_row.label if venue_row is not None else seat.row
        else:
            seat, sector = db.execute(
                select(Seat, Sector)
                .join(Sector, Seat.sector_id == Sector.id)
                .where(Seat.id == ticket.seat_id)
            ).one()
            row_label = seat.row
        result.append({
            "id": ticket.id,
            "code": ticket.code,
            "qr_code": generate_ticket_qr(ticket.code),
            "event_name": event.name,
            "event_date": event.starts_at,
            "venue": event.venue,
            "sector": sector.name,
            "row": row_label,
            "seat_number": seat.number,
            "price_cents": ticket.price_cents,
            "buyer_name": order.buyer_name,
            "created_at": ticket.created_at,
        })
    return result


def create_order(db: Session, order_data):
    try:
        if len(order_data.seat_ids) > settings.max_seats_per_order:
            raise OrderLimitExceededError(
                "Maximum seats per order exceeded"
            )

        event = db.scalar(
            select(Event)
            .where(Event.id == order_data.event_id)
            .with_for_update()
        )

        if event is None:
            raise EventNotFoundError("Event not found")

        if event.starts_at <= datetime.now(timezone.utc):
            raise EventAlreadyStartedError(
                "Tickets cannot be sold after the event starts"
            )

        if event.venue_id:
            seat_rows = db.execute(
                select(EventSeat, VenueSeat, VenueSector)
                .join(VenueSeat, EventSeat.venue_seat_id == VenueSeat.id)
                .join(VenueSector, VenueSeat.venue_sector_id == VenueSector.id)
                .where(
                    EventSeat.id.in_(order_data.seat_ids),
                    EventSeat.event_id == order_data.event_id
                )
                .order_by(EventSeat.id)
                .with_for_update(of=EventSeat)
            ).all()
            if len(seat_rows) != len(order_data.seat_ids):
                raise SeatsUnavailableError("One or more seats do not belong to this event")
            for event_seat, venue_seat, sector in seat_rows:
                if event_seat.status != "FREE":
                    raise SeatsUnavailableError("One or more seats are no longer available")
            total_cents = sum(
                event_seat.price_cents
                for event_seat, _, _ in seat_rows
            )
        else:
            seat_rows = db.execute(
            select(Seat, Sector)
            .join(Sector, Seat.sector_id == Sector.id)
            .where(
                Seat.id.in_(order_data.seat_ids),
                Sector.event_id == order_data.event_id
            )
            .order_by(Seat.id)
            .with_for_update(of=Seat)
            ).all()

            if len(seat_rows) != len(order_data.seat_ids):
                raise SeatsUnavailableError("One or more seats do not belong to this event")

            for seat, sector in seat_rows:
                if seat.status != "FREE":
                    raise SeatsUnavailableError("One or more seats are no longer available")

            total_cents = sum(sector.price_cents for seat, sector in seat_rows)

        order = Order(
            code=f"ORD-{uuid.uuid4().hex[:12].upper()}",
            event_id=event.id,
            buyer_name=order_data.buyer_name,
            buyer_email=order_data.buyer_email,
            total_cents=total_cents,
            status="PAID"
        )

        db.add(order)
        db.flush()

        for row in seat_rows:
            if event.venue_id:
                event_seat, venue_seat, sector = row
                event_seat.status = "SOLD"
                ticket = Ticket(
                    code=str(uuid.uuid4()).upper(),
                    order_id=order.id,
                    event_seat_id=event_seat.id,
                    price_cents=event_seat.price_cents,
                )
            else:
                seat, sector = row
                seat.status = "SOLD"
                ticket = Ticket(code=str(uuid.uuid4()).upper(), order_id=order.id, seat_id=seat.id, price_cents=sector.price_cents)

            db.add(ticket)

        record_seat_update(
            db,
            event_id=event.id,
            seat_ids=[row[0].id for row in seat_rows]
        )

        db.commit()
        db.refresh(order)

        tickets = get_ticket_details(db, order.id)

        return {
            "order": order,
            "tickets": tickets
        }

    except Exception:
        db.rollback()
        raise


def get_order_by_code(db: Session, order_code: str, buyer_email: str):
    statement = select(Order).where(
        Order.code == order_code,
        Order.buyer_email == buyer_email
    )

    order = db.scalar(statement)

    if order is None:
        return None

    tickets = get_ticket_details(db, order.id)

    return {
        "order": order,
        "tickets": tickets
    }
