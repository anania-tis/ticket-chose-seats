from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_admin
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.venues import controller
from app.modules.venues.schemas import VenueTemplateCreate


router = APIRouter(prefix="/venues", tags=["Venue templates"])


@router.get("/templates")
def get_templates(db: Session = Depends(get_db)):
    return controller.get_templates(db)


@router.post("/templates", status_code=status.HTTP_201_CREATED)
def create_template(
    template_data: VenueTemplateCreate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    template = controller.create_template(db, template_data)
    if template is None:
        raise HTTPException(status_code=409, detail="A chave do template já existe ou está reservada.")
    return next(item for item in controller.get_templates(db) if item["id"] == template.id)
