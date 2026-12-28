
import uuid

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

    idempotency_key = str(uuid.uuid4())
    message = {
        "type": "seats_updated",
        "event_id": event_id,
        "seat_ids": seat_ids,
        "idempotency_key": idempotency_key
    }

    outbox_event = OutboxEvent(
        event_type="seats_updated",
        event_id=event_id,
        idempotency_key=idempotency_key,
        payload=message
    )

    db.add(outbox_event)
