from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database.connection import get_db
from app.modules.events import controller
from app.modules.events.schemas import EventCreate, EventResponse, EventUpdate

from app.core.dependencies import get_current_admin
from app.modules.admins.models import Admin

router = APIRouter(
    prefix="/events",
    tags=["Events"]
)

@router.post(
    "/",
    response_model=EventResponse,
    status_code=201
)
def create_event(
    event_data: EventCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        return controller.create_event(db, event_data)
    except controller.EventTemplateVersionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except controller.EventTemplateVersionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

@router.get("/", response_model=list[EventResponse])
def get_events(db: Session = Depends(get_db)):
    return controller.get_events(db)

@router.get("/templates")
def get_event_templates(db: Session = Depends(get_db)):
    return controller.get_event_templates(db)

@router.get("/{event_id}", response_model=EventResponse)
def get_event_by_id(
    event_id: int,
    db: Session = Depends(get_db)
):
    event = controller.get_event_by_id(db, event_id)

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found"
        )

    return event

@router.put("/{event_id}", response_model=EventResponse)
def update_event(
    event_id: int,
    event_data: EventUpdate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        event = controller.update_event(db, event_id, event_data)
    except controller.EventTemplateVersionNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error)) from error
    except controller.EventTemplateVersionError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found"
        )

    if event is False:
        raise HTTPException(
            status_code=409,
            detail=(
                "Não é possível trocar a versão do template de um evento "
                "com lugares ou encomendas associadas."
            ),
        )

    return event

@router.delete("/{event_id}")
def delete_event(
    event_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    event = controller.delete_event(db, event_id)

    if event is None:
        raise HTTPException(
            status_code=404,
            detail="Event not found"
        )

    if event is False:
        raise HTTPException(
            status_code=409,
            detail="Cannot delete event because it has associated orders."
        )

    return {
        "message": "Event deleted successfully",
        "event": {
            "id": event.id,
            "name": event.name,
            "venue": event.venue,
            "description": event.description,
            "starts_at": event.starts_at,
            "image_url": event.image_url
        }
    }
