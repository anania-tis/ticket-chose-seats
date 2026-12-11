from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.seats import controller
from app.modules.seats.schemas import SectorSeatsResponse

from app.core.dependencies import get_current_admin
from app.modules.admins.models import Admin


router = APIRouter(
    prefix="/seats",
    tags=["Seats"]
)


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

    return {
        "message": "Seat unblocked successfully",
        "seat_id": result.id,
        "status": result.status
    }
    