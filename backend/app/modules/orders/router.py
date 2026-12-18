
import json
import logging

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Query
)
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.core.redis import redis_client
from app.modules.orders import controller
from app.modules.orders.schemas import (
    OrderCreate,
    OrderConfirmationResponse,
    OrderLookupResponse,
)


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/orders",
    tags=["Orders"]
)


async def publish_seat_update(event_id: int, seat_ids: list[int]):
    message = {
        "type": "seats_updated",
        "event_id": event_id,
        "seat_ids": seat_ids
    }

    try:
        await redis_client.publish(
            f"event:{event_id}:seats",
            json.dumps(message)
        )

        logger.info(
            "Notificação publicada para o evento %s",
            event_id
        )

    except Exception:
        logger.exception("Falha ao publicar notificação Redis")


@router.post(
    "/",
    response_model=OrderConfirmationResponse,
    status_code=201
)
def create_order(
    order_data: OrderCreate,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db)
):
    try:
        result = controller.create_order(db, order_data)

        background_tasks.add_task(
            publish_seat_update,
            order_data.event_id,
            order_data.seat_ids
        )

        return result

    except controller.EventNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )

    except controller.EventAlreadyStartedError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )

    except controller.OrderLimitExceededError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )

    except controller.SeatsUnavailableError as error:
        raise HTTPException(
            status_code=409,
            detail=str(error)
        )


@router.get(
    "/{order_code}",
    response_model=OrderLookupResponse
)
def get_order(
    order_code: str,
    email: str = Query(..., min_length=5, max_length=255),
    db: Session = Depends(get_db)
):
    result = controller.get_order_by_code(
        db,
        order_code,
        email
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Order not found"
        )

    return result
