from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.seats import controller
from app.modules.seats.schemas import SectorSeatsResponse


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