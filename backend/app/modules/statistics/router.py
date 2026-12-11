
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.core.dependencies import get_current_admin
from app.modules.admins.models import Admin
from app.modules.statistics import controller
from app.modules.statistics.schemas import EventStatisticsResponse


router = APIRouter(
    prefix="/statistics",
    tags=["Statistics"]
)


@router.get(
    "/events/{event_id}",
    response_model=EventStatisticsResponse
)
def get_event_statistics(
    event_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    statistics = controller.get_event_statistics(db, event_id)

    if statistics is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found"
        )

    return statistics
