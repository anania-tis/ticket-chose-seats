
import asyncio
import json
import logging

from sqlalchemy import func, select

from app.core.redis import redis_client
from app.database.connection import SessionLocal
from app.modules.outbox.models import OutboxEvent


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)

logger = logging.getLogger(__name__)


MAX_RETRY_DELAY = 60
MAX_ATTEMPTS = 10


async def process_one_event() -> float | None:
    """
    Processa um evento.

    Retorna:
        None: não existem eventos pendentes.
        0: evento publicado com sucesso.
        > 0: segundos de espera antes de tentar novamente.
    """

    db = SessionLocal()

    try:
        event = db.scalar(
            select(OutboxEvent)
            .where(
                OutboxEvent.published_at.is_(None),
                OutboxEvent.failed_at.is_(None),
                OutboxEvent.attempts < MAX_ATTEMPTS,
            )
            .order_by(
                OutboxEvent.attempts,
                OutboxEvent.id
            )
            .with_for_update(skip_locked=True)
            .limit(1)
        )

        if event is None:
            db.rollback()
            return None

        try:
            channel = f"event:{event.event_id}:seats"

            await redis_client.publish(
                channel,
                json.dumps(event.payload)
            )

            event.published_at = db.scalar(select(func.now()))
            event.last_error = None
            event.attempts += 1

            db.commit()

            logger.info(
                "Evento %s publicado com sucesso.",
                event.id
            )

            return 0

        except Exception as error:
            event.attempts += 1
            event.last_error = str(error)[:2000]

            if event.attempts >= MAX_ATTEMPTS:
                event.failed_at = db.scalar(select(func.now()))
                db.commit()
                logger.error(
                    "Evento %s entrou em dead-letter após %s tentativas.",
                    event.id,
                    event.attempts
                )
                return 0

            retry_delay = min(
                2 ** (event.attempts - 1),
                MAX_RETRY_DELAY
            )

            db.commit()

            logger.warning(
                "Evento %s falhou. Tentativa %s. "
                "Nova tentativa em %s segundos.",
                event.id,
                event.attempts,
                retry_delay
            )

            return retry_delay

    except Exception:
        db.rollback()
        logger.exception("Erro ao processar Outbox.")

        return 1

    finally:
        db.close()


async def run_worker():
    logger.info("Outbox Worker iniciado.")

    try:
        while True:
            retry_delay = await process_one_event()

            if retry_delay is None:
                await asyncio.sleep(1)

            elif retry_delay > 0:
                await asyncio.sleep(retry_delay)

    finally:
        await redis_client.aclose()


if __name__ == "__main__":
    asyncio.run(run_worker())
