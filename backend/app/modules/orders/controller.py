
import uuid
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config.env import settings
from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.orders.models import Order
from app.modules.tickets.models import Ticket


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
            raise SeatsUnavailableError(
                "One or more seats do not belong to this event"
            )

        for seat, sector in seat_rows:
            if seat.status != "FREE":
                raise SeatsUnavailableError(
                    "One or more seats are no longer available"
                )

        total_cents = sum(
            sector.price_cents
            for seat, sector in seat_rows
        )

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

        for seat, sector in seat_rows:
            seat.status = "SOLD"

            ticket = Ticket(
                code=str(uuid.uuid4()).upper(),
                order_id=order.id,
                seat_id=seat.id,
                price_cents=sector.price_cents
            )

            db.add(ticket)

        db.commit()
        db.refresh(order)

        tickets = db.scalars(
            select(Ticket)
            .where(Ticket.order_id == order.id)
            .order_by(Ticket.created_at)
        ).all()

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

    tickets = db.scalars(
        select(Ticket)
        .where(Ticket.order_id == order.id)
        .order_by(Ticket.created_at)
    ).all()

    return {
        "order": order,
        "tickets": tickets
    }
