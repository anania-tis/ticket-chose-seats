
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.modules.events.models import Event
from app.modules.sectors.models import Sector
from app.modules.seats.models import Seat
from app.modules.orders.models import Order
from app.modules.tickets.models import Ticket
from app.modules.venues.models import EventSeat


def get_event_statistics(db: Session, event_id: int):
    event = db.query(Event).filter(Event.id == event_id).first()

    if event is None:
        return None

    if event.venue_id:
        seat_counts = (
            db.query(EventSeat.status, func.count(EventSeat.id))
            .filter(EventSeat.event_id == event_id)
            .group_by(EventSeat.status)
            .all()
        )
    else:
        seat_counts = (
            db.query(Seat.status, func.count(Seat.id))
            .join(Sector, Seat.sector_id == Sector.id)
            .filter(Sector.event_id == event_id)
            .group_by(Seat.status)
            .all()
        )

    counts = {
        "FREE": 0,
        "SOLD": 0,
        "BLOCKED": 0,
    }

    for status, count in seat_counts:
        counts[status] = count

    revenue = (
        db.query(func.coalesce(func.sum(Ticket.price_cents), 0))
        .join(Order, Ticket.order_id == Order.id)
        .filter(
            Order.event_id == event_id,
            Order.status == "PAID"
        )
        .scalar()
    )

    return {
        "event_id": event_id,
        "total_seats": sum(counts.values()),
        "sold_seats": counts["SOLD"],
        "available_seats": counts["FREE"],
        "blocked_seats": counts["BLOCKED"],
        "revenue_cents": revenue,
    }
