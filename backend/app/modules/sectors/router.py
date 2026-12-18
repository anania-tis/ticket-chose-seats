
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_admin
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.sectors import controller
from app.modules.sectors.schemas import SectorCreate, SectorResponse


router = APIRouter(
    prefix="/sectors",
    tags=["Sectors"]
)


@router.post(
    "/",
    response_model=SectorResponse,
    status_code=201
)
def create_sector(
    sector_data: SectorCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    sector = controller.create_sector_with_seats(db, sector_data)

    if sector is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found"
        )

    return sector


@router.get(
    "/event/{event_id}",
    response_model=list[SectorResponse]
)
def get_sectors_by_event(
    event_id: int,
    db: Session = Depends(get_db)
):
    return controller.get_sectors_by_event(db, event_id)
