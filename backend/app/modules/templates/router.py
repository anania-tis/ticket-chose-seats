from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_admin
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.sectors.schemas import SectorResponse
from app.modules.templates.schemas import (
    ApplyTemplateRequest,
    CustomTemplateCreate,
    CustomTemplateSummary,
    LayoutSummary,
    LayoutTemplate,
    VenueSummary,
)
from app.modules.templates.service import (
    apply_custom_template_to_event,
    apply_layout_to_event,
    create_custom_template,
    delete_custom_template,
    get_custom_template,
    list_all_layouts,
    list_custom_templates,
    list_layouts,
    list_venues,
    load_layout,
    update_custom_template,
)

router = APIRouter(
    prefix="/api/templates",
    tags=["Templates"]
)


@router.get("/venues", response_model=list[VenueSummary])
def get_venues():
    return list_venues()


@router.get("/layouts", response_model=list[LayoutSummary])
def get_all_layouts():
    return list_all_layouts()


# ============================================================
# TEMPLATES PERSONALIZADOS (base de dados)
# ============================================================

@router.get("/custom", response_model=list[CustomTemplateSummary])
def get_custom_templates(db: Session = Depends(get_db)):
    return list_custom_templates(db)


@router.post(
    "/custom",
    response_model=CustomTemplateSummary,
    status_code=201
)
def post_custom_template(
    payload: CustomTemplateCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        template = create_custom_template(db, payload)
        return CustomTemplateSummary(
            id=template.id,
            name=template.name,
            category=template.category,
            venue_id=template.venue_id,
            sector_count=len(template.sectors or []),
            seat_count=sum(
                len(row.get("seats", []))
                for sector in (template.sectors or [])
                for row in sector.get("rows", [])
            ),
            updated_at=template.updated_at.isoformat()
            if template.updated_at else None,
        )
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


@router.get("/custom/{template_id}", response_model=LayoutTemplate)
def get_custom_template_by_id(
    template_id: int,
    db: Session = Depends(get_db)
):
    try:
        template = get_custom_template(db, template_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    sectors = template.sectors or []
    return LayoutTemplate(
        id=f"custom-{template.id}",
        name=template.name,
        venue_id=template.venue_id or "custom",
        version=1,
        category=template.category,
        sectors=sectors,
    )


@router.put("/custom/{template_id}", response_model=CustomTemplateSummary)
def put_custom_template(
    template_id: int,
    payload: CustomTemplateCreate,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        template = update_custom_template(db, template_id, payload)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))

    sectors = template.sectors or []
    return CustomTemplateSummary(
        id=template.id,
        name=template.name,
        category=template.category,
        venue_id=template.venue_id,
        sector_count=len(sectors),
        seat_count=sum(
            len(row.get("seats", []))
            for sector in sectors
            for row in sector.get("rows", [])
        ),
        updated_at=template.updated_at.isoformat()
        if template.updated_at else None,
    )


@router.delete("/custom/{template_id}", status_code=204)
def remove_custom_template(
    template_id: int,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        delete_custom_template(db, template_id)
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))


@router.post(
    "/custom/{template_id}/apply",
    response_model=list[SectorResponse],
    status_code=201
)
def apply_custom_template(
    template_id: int,
    payload: ApplyTemplateRequest,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        return apply_custom_template_to_event(
            db=db,
            event_id=payload.event_id,
            template_id=template_id,
        )
    except FileNotFoundError as error:
        raise HTTPException(status_code=404, detail=str(error))
    except ValueError as error:
        raise HTTPException(status_code=422, detail=str(error))


# ============================================================
# LAYOUTS DO CATÁLOGO
# ============================================================

@router.get(
    "/{venue_id}/layouts",
    response_model=list[LayoutSummary]
)
def get_layouts(venue_id: str):
    try:
        return list_layouts(venue_id)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Recinto não encontrado."
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )


@router.get(
    "/{venue_id}/layouts/{layout_id}",
    response_model=LayoutTemplate
)
def get_layout(venue_id: str, layout_id: str):
    try:
        return load_layout(venue_id=venue_id, layout_id=layout_id)
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="Layout não encontrado."
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )


@router.post(
    "/{venue_id}/layouts/{layout_id}/apply",
    response_model=list[SectorResponse],
    status_code=201
)
def apply_layout(
    venue_id: str,
    layout_id: str,
    payload: ApplyTemplateRequest,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin)
):
    try:
        return apply_layout_to_event(
            db=db,
            event_id=payload.event_id,
            venue_id=venue_id,
            layout_id=layout_id,
        )
    except FileNotFoundError as error:
        raise HTTPException(
            status_code=404,
            detail=str(error)
        )
    except ValueError as error:
        raise HTTPException(
            status_code=422,
            detail=str(error)
        )
