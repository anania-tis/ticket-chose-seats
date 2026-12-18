
import json
import logging

from fastapi import (
    APIRouter,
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


@router.post(
    "/",
    response_model=OrderConfirmationResponse,
    status_code=201
)
def create_order(
    order_data: OrderCreate,
    db: Session = Depends(get_db)
):
    try:
        result = controller.create_order(db, order_data)

        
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
