
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.orders import controller
from app.modules.orders.schemas import OrderCreate, OrderResponse


router = APIRouter(
    prefix="/orders",
    tags=["Orders"]
)


@router.post(
    "/",
    response_model=OrderResponse,
    status_code=201
)
def create_order(
    order_data: OrderCreate,
    db: Session = Depends(get_db)
):
    try:
        return controller.create_order(db, order_data)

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
