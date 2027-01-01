
import json
import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.seats import controller
from app.modules.seats.schemas import (
    EventSeatMapResponse,
    SectorSeatsResponse,
)
from app.modules.sectors.models import Sector

from app.core.dependencies import get_current_admin
from app.core.redis import redis_client
from app.modules.admins.models import Admin


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/seats",
    tags=["Seats"]
)


@router.get(
    "/event/{event_id}/map",
    response_model=EventSeatMapResponse,
)
def get_event_seat_map(
    event_id: int,
    db: Session = Depends(get_db),
):
    result = controller.get_event_seat_map(db, event_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event not found")
    return result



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


@router.get(
    "/event/{event_id}/sector/{sector_id}",
    response_model=SectorSeatsResponse
)
def get_event_seats_by_sector(
    event_id: int,
    sector_id: int,
    db: Session = Depends(get_db)
):
    result = controller.get_event_seats_by_sector(db, event_id, sector_id)
    if result is None or not result["rows"]:
        raise HTTPException(status_code=404, detail="Sector not found")
    return result


@router.patch("/event/{event_id}/seat/{event_seat_id}/block")
def block_event_seat(
    event_id: int,
    event_seat_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    result = controller.block_event_seat(db, event_id, event_seat_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event seat not found")
    if result is False:
        raise HTTPException(status_code=409, detail="Sold seats cannot be blocked")
    return {
        "message": "Event seat blocked successfully",
        "event_id": result.event_id,
        "event_seat_id": result.id,
        "status": result.status,
    }


@router.patch("/event/{event_id}/seat/{event_seat_id}/unblock")
def unblock_event_seat(
    event_id: int,
    event_seat_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    result = controller.unblock_event_seat(db, event_id, event_seat_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Event seat not found")
    if result is False:
        raise HTTPException(status_code=409, detail="Only blocked seats can be unblocked")
    return {
        "message": "Event seat unblocked successfully",
        "event_id": result.event_id,
        "event_seat_id": result.id,
        "status": result.status,
    }


@router.patch("/{seat_id}/block")
def block_seat(
    seat_id: int,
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

    

    return {
        "message": "Seat blocked successfully",
        "seat_id": result.id,
        "status": result.status
    }


@router.patch("/{seat_id}/unblock")
def unblock_seat(
    seat_id: int,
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

    

    return {
        "message": "Seat unblocked successfully",
        "seat_id": result.id,
        "status": result.status
    }
