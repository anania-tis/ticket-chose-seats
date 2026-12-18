
import json
import logging

from fastapi import APIRouter, Depends, HTTPException, BackgroundTasks
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.seats import controller
from app.modules.seats.schemas import SectorSeatsResponse
from app.modules.sectors.models import Sector

from app.core.dependencies import get_current_admin
from app.core.redis import redis_client
from app.modules.admins.models import Admin


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/seats",
    tags=["Seats"]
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

    except Exception:
        logger.exception("Erro ao publicar actualização dos assentos")


@router.get(
    "/sector/{sector_id}",
    response_model=SectorSeatsResponse
)
def get_seats_by_sector(
    sector_id: int,
    db: Session = Depends(get_db)
):
    result = controller.get_seats_by_sector(db, sector_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Sector not found"
        )

    return result


@router.patch("/{seat_id}/block")
def block_seat(
    seat_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    result = controller.block_seat(db, seat_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Seat not found"
        )

    if result is False:
        raise HTTPException(
            status_code=409,
            detail="Sold seats cannot be blocked"
        )

    event_id = db.scalar(
        select(Sector.event_id).where(
            Sector.id == result.sector_id
        )
    )

    background_tasks.add_task(
        publish_seat_update,
        event_id,
        [result.id]
    )

    return {
        "message": "Seat blocked successfully",
        "seat_id": result.id,
        "status": result.status
    }


@router.patch("/{seat_id}/unblock")
def unblock_seat(
    seat_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    result = controller.unblock_seat(db, seat_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Seat not found"
        )

    if result is False:
        raise HTTPException(
            status_code=409,
            detail="Only blocked seats can be unblocked"
        )

    event_id = db.scalar(
        select(Sector.event_id).where(
            Sector.id == result.sector_id
        )
    )

    background_tasks.add_task(
        publish_seat_update,
        event_id,
        [result.id]
    )

    return {
        "message": "Seat unblocked successfully",
        "seat_id": result.id,
        "status": result.status
    }
