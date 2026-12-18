
from sqlalchemy.orm import Session

from app.modules.outbox.models import OutboxEvent


def record_seat_update(
    db: Session,
    event_id: int,
    seat_ids: list[int]
) -> None:
    """
    Regista uma actualização de assentos na mesma
    transacção da operação de negócio.

    Não faz commit. O controller é responsável
    por confirmar ou reverter toda a transacção.
    """

    message = {
        "type": "seats_updated",
        "event_id": event_id,
        "seat_ids": seat_ids
    }

    outbox_event = OutboxEvent(
        event_type="seats_updated",
        event_id=event_id,
        payload=message
    )

    db.add(outbox_event)
