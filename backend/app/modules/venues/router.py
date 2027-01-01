from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_admin
from app.database.connection import get_db
from app.modules.admins.models import Admin
from app.modules.venues import controller
from app.modules.venues.schemas import (
    VenueTemplateCreate,
    VenueTemplateIdentityCreate,
    VenueTemplateVersionResponse,
    VenueTemplateVersionSummary,
    VenueTemplateVersionedIdentityResponse,
    VenueTemplateVersionWrite,
)
from app.modules.venues.template_versioning import (
    TemplateNotFoundError,
    TemplateVersionError,
    TemplateVersionNotFoundError,
    TemplateIdentityConflictError,
    create_next_template_version,
    create_template_identity,
    get_template,
    get_template_version,
    list_template_versions,
    list_templates,
    publish_template_version,
    retire_template_version,
    update_draft_template_version,
    validate_template_version,
)


router = APIRouter(prefix="/venues", tags=["Venue templates"])


def _template_version_http_error(error: ValueError) -> HTTPException:
    if isinstance(error, TemplateIdentityConflictError):
        return HTTPException(status_code=409, detail=str(error))
    if isinstance(error, (TemplateNotFoundError, TemplateVersionNotFoundError)):
        return HTTPException(status_code=404, detail=str(error))
    if isinstance(error, TemplateVersionError):
        return HTTPException(status_code=409, detail=str(error))
    return HTTPException(status_code=422, detail=str(error))


def _get_version_for_template(db: Session, template_id: int, version_id: int):
    version = get_template_version(db, version_id)
    if version.template_id != template_id:
        raise TemplateVersionNotFoundError("Versão do template não encontrada.")
    return version


@router.get(
    "/templates/versioned",
    response_model=list[VenueTemplateVersionedIdentityResponse],
)
def get_versioned_templates(
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    return list_templates(db)


@router.post(
    "/templates/versioned",
    response_model=VenueTemplateVersionedIdentityResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_versioned_template_identity(
    template_data: VenueTemplateIdentityCreate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        template = create_template_identity(db, template_data.key)
        return get_template(db, template.id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.get(
    "/templates/versioned/{template_id}/versions",
    response_model=list[VenueTemplateVersionSummary],
)
def get_versioned_template_history(
    template_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        return list_template_versions(db, template_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.post(
    "/templates/versioned/{template_id}/versions",
    response_model=VenueTemplateVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_versioned_template_draft(
    template_id: int,
    version_data: VenueTemplateVersionWrite,
    db: Session = Depends(get_db),
    admin: Admin = Depends(get_current_admin),
):
    try:
        version = create_next_template_version(
            db,
            template_id,
            version_data.schema_version,
            version_data.document,
            created_by_admin_id=admin.id,
        )
        return get_template_version(db, version.id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.get(
    "/templates/versioned/{template_id}/versions/{version_id}",
    response_model=VenueTemplateVersionResponse,
)
def get_versioned_template_version(
    template_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        return _get_version_for_template(db, template_id, version_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.put(
    "/templates/versioned/{template_id}/versions/{version_id}",
    response_model=VenueTemplateVersionResponse,
)
def update_versioned_template_draft(
    template_id: int,
    version_id: int,
    version_data: VenueTemplateVersionWrite,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        _get_version_for_template(db, template_id, version_id)
        update_draft_template_version(
            db,
            version_id,
            version_data.schema_version,
            version_data.document,
        )
        return get_template_version(db, version_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.post(
    "/templates/versioned/{template_id}/versions/{version_id}/validate",
    response_model=VenueTemplateVersionResponse,
)
def validate_versioned_template(
    template_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        _get_version_for_template(db, template_id, version_id)
        validate_template_version(db, version_id)
        return get_template_version(db, version_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.post(
    "/templates/versioned/{template_id}/versions/{version_id}/publish",
    response_model=VenueTemplateVersionResponse,
)
def publish_versioned_template(
    template_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        _get_version_for_template(db, template_id, version_id)
        publish_template_version(db, version_id)
        return get_template_version(db, version_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


@router.post(
    "/templates/versioned/{template_id}/versions/{version_id}/retire",
    response_model=VenueTemplateVersionResponse,
)
def retire_versioned_template(
    template_id: int,
    version_id: int,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    try:
        _get_version_for_template(db, template_id, version_id)
        retire_template_version(db, version_id)
        return get_template_version(db, version_id)
    except ValueError as error:
        raise _template_version_http_error(error) from error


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


@router.put("/templates/{venue_id}")
def update_template(
    venue_id: int,
    template_data: VenueTemplateCreate,
    db: Session = Depends(get_db),
    _admin: Admin = Depends(get_current_admin),
):
    template = controller.update_template(db, venue_id, template_data)
    if template is None:
        raise HTTPException(status_code=404, detail="Template não encontrado.")
    if template is False:
        raise HTTPException(
            status_code=409,
            detail="Este template já está associado a eventos. Podes editar preços e nomes, mas não a quantidade de sectores, filas ou lugares.",
        )
    return next(item for item in controller.get_templates(db) if item["id"] == template.id)
